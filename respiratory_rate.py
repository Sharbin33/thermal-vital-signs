"""
respiratory_rate.py -- Respiratory Rate estimation from thermal video.

Pipeline:
  1. Load thermal video (grayscale or convert from BGR)
  2. Per-frame: detect nasal ROI via MediaPipe Face Mesh (landmarks 4 & 13)
  3. Extract mean pixel intensity within the nasal ROI for each frame
  4. Z-score normalize the intensity signal
  5. Butterworth bandpass filter (0.1 - 0.5 Hz = 6 - 30 breaths/min)
  6. Peak detection (scipy.signal.find_peaks) -> count peaks -> breaths/min

References:
  - IMPLEMENTATION_PLAN.md (Tier 1, item 2)
  - Contactless-Vital-Sign-Mearuremet-main reference repo
  - Standard adult resting RR: 12-20 bpm (bradypnea < 12, tachypnea > 20)

Honesty notes:
  - This has NOT been validated on a large dataset.
  - Accuracy depends on thermal video quality, frame rate, and subject distance.
  - The nasal ROI tracking via MediaPipe Face Mesh may not work reliably on
    thermal images (it was trained on RGB); fallback to fixed-region tracking
    is provided.
"""

import cv2
import numpy as np
import traceback

import thermal_palette

# Optional imports -- fail gracefully if not installed
try:
    import mediapipe as mp
    HAS_MEDIAPIPE = True
except ImportError:
    HAS_MEDIAPIPE = False
    print("[WARN] mediapipe not installed. Nasal ROI tracking will use fixed-region fallback.")

try:
    from scipy.signal import butter, filtfilt, find_peaks
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False
    print("[ERROR] scipy not installed. Respiratory rate estimation will not work.")


def _get_nasal_roi_mediapipe(gray_frame, face_mesh_result, frame_h, frame_w):
    """Extract nasal ROI using MediaPipe Face Mesh landmarks 4 (nose tip) and 13 (upper lip).
    
    Returns (x_center, y_center, roi_half_width, roi_half_height) or None if no face detected.
    The ROI is the rectangular region between landmarks 4 and 13, expanded slightly.
    """
    if face_mesh_result.multi_face_landmarks is None:
        return None
    
    face_landmarks = face_mesh_result.multi_face_landmarks[0]
    
    # Landmark 4 = nose tip, Landmark 13 = upper lip center (just below the nose)
    nose_tip = face_landmarks.landmark[4]
    upper_lip = face_landmarks.landmark[13]
    
    # Convert normalized coordinates to pixel coordinates
    nose_x = int(nose_tip.x * frame_w)
    nose_y = int(nose_tip.y * frame_h)
    lip_x = int(upper_lip.x * frame_w)
    lip_y = int(upper_lip.y * frame_h)
    
    # ROI center is midpoint between nose tip and upper lip
    cx = (nose_x + lip_x) // 2
    cy = (nose_y + lip_y) // 2
    
    # ROI size based on distance between landmarks (adaptive)
    dist = max(abs(lip_y - nose_y), 5)
    roi_half_h = max(dist, 8)
    roi_half_w = max(int(dist * 1.5), 12)  # Wider than tall to capture both nostrils
    
    return (cx, cy, roi_half_w, roi_half_h)


def _get_nasal_roi_fixed(gray_frame, frame_h, frame_w, prev_roi=None):
    """Fallback: estimate nasal ROI using thermal hotspot detection.
    
    Assumes the face is roughly centered and the nostril region is in
    the lower-center portion of the brightest (warmest) area.
    """
    # Use adaptive thresholding to find the warm face region
    min_val, max_val, _, _ = cv2.minMaxLoc(gray_frame)
    thresh_val = min_val + (max_val - min_val) * 0.6
    _, mask = cv2.threshold(gray_frame, thresh_val, 255, cv2.THRESH_BINARY)
    
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    
    largest = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(largest)
    
    # Nasal region: approximately 45-55% of face height, centered horizontally
    cx = x + w // 2
    cy = y + int(h * 0.50)
    roi_half_w = max(int(w * 0.15), 8)
    roi_half_h = max(int(h * 0.08), 5)
    
    return (cx, cy, roi_half_w, roi_half_h)


def _extract_roi_mean(gray_frame, roi, frame_h, frame_w):
    """Extract mean intensity from the ROI region, with bounds checking."""
    if roi is None:
        return None
    
    cx, cy, hw, hh = roi
    x1 = max(0, cx - hw)
    x2 = min(frame_w, cx + hw)
    y1 = max(0, cy - hh)
    y2 = min(frame_h, cy + hh)
    
    if x2 <= x1 or y2 <= y1:
        return None
    
    roi_pixels = gray_frame[y1:y2, x1:x2]
    if roi_pixels.size == 0:
        return None
    if roi_pixels.dtype.kind == "f":
        # pseudo-intensity from palette inversion: NaN = off-palette (edge overlay)
        valid = np.isfinite(roi_pixels)
        if valid.mean() < 0.5:
            return None
        return float(roi_pixels[valid].mean())
    return float(np.mean(roi_pixels))


def _bandpass_filter(signal, fps, low_hz=0.1, high_hz=0.5, order=3):
    """Apply Butterworth bandpass filter.
    
    Default passband: 0.1 - 0.5 Hz = 6 - 30 breaths/min (adult resting range).
    """
    nyquist = fps / 2.0
    if nyquist <= low_hz:
        # FPS too low for this filter -- return signal unchanged
        return signal
    
    # Clamp high_hz to just below nyquist
    high_hz = min(high_hz, nyquist * 0.95)
    
    b, a = butter(order, [low_hz / nyquist, high_hz / nyquist], btype='band')
    
    # Need enough samples for filtfilt (at least 3x filter order + 1)
    min_samples = 3 * max(len(a), len(b)) + 1
    if len(signal) < min_samples:
        return signal
    
    filtered = filtfilt(b, a, signal)
    return filtered


# --- Frame-timing / freeze handling -------------------------------------------
# Phone-recorded FLIR clips are variable-frame-rate (dt ~60-300 ms) and many have
# a ~1.3-1.5 s stall near the start. Two different problems, two different fixes:
#   * jitter  -> resample onto a uniform time grid using real per-frame timestamps
#   * freeze  -> real data is missing; NEVER interpolate across it. We detect
#                frozen spans and analyse only the longest contiguous clean
#                segment (for an early freeze this == "start after the freeze").
FREEZE_MIN_S = 0.5          # a stall/duplicate run longer than this is a freeze
# A frame is a duplicate only if it is a near-exact copy: MAX |diff| over the
# full-res gray frame <= 2. (A mean-diff threshold wrongly flags static scenes:
# the synthetic test clip has mean diff ~0.01 but max diff >= 4; real FLIR clips
# have max diff >= 42 between genuine consecutive frames.)
DUP_DIFF_THRESH = 2


def _find_freeze_spans(ts, frame_diffs):
    """Return list of frozen spans {start_s, end_s, kind} and per-gap break mask.

    ts: real per-frame timestamps (s), len N.  frame_diffs: len N-1, max abs
    gray difference between frame i and i+1.  A 'break' between i and i+1 means the
    signal must not be treated as continuous across that boundary.
    """
    ts = np.asarray(ts, dtype=float)
    frame_diffs = np.asarray(frame_diffs, dtype=float)
    n = len(ts)
    breaks = np.zeros(max(n - 1, 0), dtype=bool)
    spans = []
    if n < 2:
        return spans, breaks
    dt = np.diff(ts)
    # (1) timestamp gaps: no frames delivered for > FREEZE_MIN_S
    for i in np.where(dt > FREEZE_MIN_S)[0]:
        breaks[i] = True
        spans.append({"start_s": round(ts[i], 2), "end_s": round(ts[i + 1], 2), "kind": "timestamp_gap"})
    # (2) runs of near-identical frames lasting > FREEZE_MIN_S of real time
    dup = frame_diffs <= DUP_DIFF_THRESH
    i = 0
    while i < len(dup):
        if dup[i]:
            j = i
            while j + 1 < len(dup) and dup[j + 1]:
                j += 1
            # frames i .. j+1 are identical
            if ts[j + 1] - ts[i] > FREEZE_MIN_S:
                breaks[i:j + 1] = True
                spans.append({"start_s": round(ts[i], 2), "end_s": round(ts[j + 1], 2), "kind": "duplicate_frames"})
            i = j + 1
        else:
            i += 1
    spans.sort(key=lambda s: s["start_s"])
    return spans, breaks


def _longest_clean_segment(ts, breaks):
    """Index range [a, b] (inclusive) of the longest-duration run with no breaks."""
    best = (0, 0)
    a = 0
    n = len(ts)
    for k in range(n - 1):
        if breaks[k]:
            if ts[k] - ts[a] > ts[best[1]] - ts[best[0]]:
                best = (a, k)
            a = k + 1
    if ts[n - 1] - ts[a] > ts[best[1]] - ts[best[0]]:
        best = (a, n - 1)
    return best


def estimate_respiratory_rate(video_path, debug=False):
    """Estimate respiratory rate from a thermal video file.
    
    Args:
        video_path: Path to a thermal video file (.mp4, .avi, etc.)
        debug: If True, return additional diagnostic data (signal traces, ROI coords)
    
    Returns:
        dict with:
            - respiratory_rate_bpm: float or None (breaths per minute)
            - total_breaths: int (number of peaks detected)
            - duration_seconds: float (video duration)
            - fps: float (frames per second)
            - total_frames: int
            - frames_with_roi: int (frames where nasal ROI was detected)
            - roi_method: str ("mediapipe" or "fixed_region")
            - confidence: str ("high", "medium", "low", "failed")
            - validation_note: str
            - error: str (if something went wrong)
            + debug fields if debug=True
    """
    if not HAS_SCIPY:
        return {"error": "scipy is required for respiratory rate estimation. Install with: pip install scipy"}
    
    result = {
        "respiratory_rate_bpm": None,
        "total_breaths": None,
        "duration_seconds": None,
        "fps": None,
        "total_frames": 0,
        "frames_with_roi": 0,
        "roi_method": None,
        "confidence": "failed",
        "validation_note": "Not yet validated -- provide a self-recorded clip with hand-counted breaths for comparison.",
        "rr_category": None,
    }
    
    # Open video
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        result["error"] = f"Could not open video file: {video_path}"
        return result
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    
    if fps <= 0 or total_frames <= 0:
        result["error"] = f"Invalid video metadata: fps={fps}, frames={total_frames}"
        cap.release()
        return result
    
    duration = total_frames / fps
    result["fps"] = round(fps, 2)
    result["total_frames"] = total_frames
    result["duration_seconds"] = round(duration, 2)
    
    if duration < 5:
        result["error"] = f"Video too short ({duration:.1f}s). Need at least 5 seconds for RR estimation."
        cap.release()
        return result
    
    # Initialize MediaPipe Face Mesh if available
    face_mesh = None
    roi_method = "fixed_region"
    if HAS_MEDIAPIPE:
        try:
            mp_face_mesh = mp.solutions.face_mesh
            face_mesh = mp_face_mesh.FaceMesh(
                static_image_mode=False,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.3,
                min_tracking_confidence=0.3
            )
            roi_method = "mediapipe"
        except Exception as e:
            print(f"[WARN] MediaPipe Face Mesh init failed: {e}. Using fixed-region fallback.")
    
    result["roi_method"] = roi_method
    
    # Extract per-frame nasal ROI intensity
    intensity_signal = []
    roi_coords_log = []  # for debug
    frames_with_roi = 0
    prev_roi = None
    
    frame_ts = []        # real per-frame timestamps (s)
    frame_diffs = []     # max |diff| vs previous frame (full-res gray)
    roi_per_frame = []
    prev_gray = None
    gray_signal = []     # naive BGR2GRAY over the same ROI (diagnostic only)
    use_palette_lut = None   # decided on the first frame
    last_mp_roi = None
    frames_mediapipe = 0

    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_ts.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0)

        # Convert to grayscale if needed
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame

        if prev_gray is not None:
            frame_diffs.append(int(cv2.absdiff(gray, prev_gray).max()))
        prev_gray = gray

        # Intensity image: rainbow-palette footage is inverted through the
        # palette LUT (monotonic pseudo-intensity); anything else keeps gray.
        if use_palette_lut is None:
            use_palette_lut = len(frame.shape) == 3 and thermal_palette.is_rainbow_palette(frame)
        if use_palette_lut:
            intens = thermal_palette.bgr_to_pseudo_intensity(frame)
            intens_u8 = np.nan_to_num(intens, nan=0.0).astype(np.uint8)
        else:
            intens = gray
            intens_u8 = gray

        roi = None

        # Try MediaPipe first
        if face_mesh is not None:
            # MediaPipe needs RGB input
            if len(frame.shape) == 3:
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            else:
                rgb_frame = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)

            mp_result = face_mesh.process(rgb_frame)
            roi = _get_nasal_roi_mediapipe(gray, mp_result, frame_h, frame_w)
            if roi is not None:
                last_mp_roi = roi
                frames_mediapipe += 1
            elif last_mp_roi is not None:
                # Missed detection: hold the last face-mesh ROI rather than
                # jumping to the whole-frame warm-blob fallback (neck/shirt).
                roi = last_mp_roi

        # Fallback to fixed region if MediaPipe unavailable / never detected
        if roi is None:
            roi = _get_nasal_roi_fixed(intens_u8, frame_h, frame_w, prev_roi)

        # Extract mean intensity
        mean_val = _extract_roi_mean(intens, roi, frame_h, frame_w)
        gray_val = _extract_roi_mean(gray, roi, frame_h, frame_w)
        gray_signal.append(gray_val if gray_val is not None else (gray_signal[-1] if gray_signal else 0.0))
        roi_per_frame.append(roi if mean_val is not None else None)

        if mean_val is not None:
            intensity_signal.append(mean_val)
            frames_with_roi += 1
            prev_roi = roi
            if debug:
                roi_coords_log.append({"frame": frame_idx, "roi": roi, "mean": mean_val})
        else:
            # Interpolate: use last known value if available
            if intensity_signal:
                intensity_signal.append(intensity_signal[-1])
            else:
                intensity_signal.append(0)
        
        frame_idx += 1
    
    cap.release()
    if face_mesh is not None:
        face_mesh.close()
    
    result["frames_with_roi"] = frames_with_roi
    result["total_frames"] = frame_idx
    result["intensity_mode"] = "rainbow_palette_lut (approximate)" if use_palette_lut else "grayscale"
    result["mediapipe_detection_rate"] = round(frames_mediapipe / max(frame_idx, 1), 3) if face_mesh is not None else None
    
    # Need at minimum some frames with valid ROI
    roi_ratio = frames_with_roi / max(frame_idx, 1)
    if frames_with_roi < 10 or roi_ratio < 0.3:
        result["error"] = f"Insufficient ROI detections: {frames_with_roi}/{frame_idx} frames ({roi_ratio:.0%}). Check if the face/nose is visible in the video."
        result["confidence"] = "failed"
        return result
    
    # --- Real timestamps, freeze detection, segment selection, uniform resampling
    ts = np.array(frame_ts, dtype=np.float64)
    if len(ts) < 2 or not np.all(np.diff(ts) > 0):
        # Container gave no usable timestamps -> fall back to nominal fps
        ts = np.arange(frame_idx, dtype=np.float64) / fps
        result["timing_source"] = "nominal_fps (no per-frame timestamps)"
    else:
        result["timing_source"] = "per_frame_timestamps"
    freeze_spans, breaks = _find_freeze_spans(ts, frame_diffs)
    seg_a, seg_b = _longest_clean_segment(ts, breaks)
    eff_duration = float(ts[seg_b] - ts[seg_a])
    result["freeze_detected"] = bool(freeze_spans)
    result["freeze_spans"] = freeze_spans
    if freeze_spans:
        result["freeze_handling"] = (
            f"excluded; analysed longest clean segment {ts[seg_a]:.2f}-{ts[seg_b]:.2f}s "
            f"(no interpolation across freeze)")
    else:
        result["freeze_handling"] = "none needed"
    result["analysis_window_s"] = [round(float(ts[seg_a]), 2), round(float(ts[seg_b]), 2)]
    result["effective_duration_seconds"] = round(eff_duration, 2)
    mid = (seg_a + seg_b) // 2
    result["roi_at_segment_midpoint"] = {
        "frame_index": int(mid), "time_s": round(float(ts[mid]), 2),
        "roi_cx_cy_halfw_halfh": [int(v) for v in roi_per_frame[mid]] if roi_per_frame[mid] is not None else None,
    }

    seg_ts = ts[seg_a:seg_b + 1]
    seg_sig = np.array(intensity_signal[seg_a:seg_b + 1], dtype=np.float64)
    if len(seg_ts) < 10 or eff_duration <= 0:
        result["error"] = f"No usable clean segment after freeze exclusion ({len(seg_ts)} frames, {eff_duration:.1f}s)."
        result["confidence"] = "insufficient_signal"
        return result
    # Uniform grid at the segment's median real frame rate (jitter fix only --
    # the segment contains no gap > FREEZE_MIN_S, so nothing is fabricated).
    fps = 1.0 / float(np.median(np.diff(seg_ts)))
    grid = np.arange(seg_ts[0], seg_ts[-1], 1.0 / fps)
    signal = np.interp(grid, seg_ts, seg_sig)
    gray_resampled = np.interp(grid, seg_ts, np.array(gray_signal[seg_a:seg_b + 1], dtype=np.float64))
    duration = eff_duration
    result["analysis_fps_resampled"] = round(fps, 3)

    # Z-score normalize
    signal_mean = np.mean(signal)
    signal_std = np.std(signal)
    if signal_std < 1e-6:
        result["error"] = "No variation in nasal ROI intensity -- cannot detect breathing. Ensure the video contains thermal data showing nasal airflow."
        result["confidence"] = "failed"
        return result
    
    signal_normalized = (signal - signal_mean) / signal_std
    
    # Bandpass filter (0.1 - 0.5 Hz = 6 - 30 bpm)
    filtered_signal = _bandpass_filter(signal_normalized, fps, low_hz=0.1, high_hz=0.5, order=3)
    
    # Peak detection
    # Minimum distance between peaks: at least 1 second (corresponds to 60 bpm max)
    min_distance = max(int(fps * 1.0), 1)
    # Minimum prominence to filter noise
    prominence = 0.3 * np.std(filtered_signal) if np.std(filtered_signal) > 0 else 0.1
    
    peaks, peak_properties = find_peaks(
        filtered_signal,
        distance=min_distance,
        prominence=max(prominence, 0.05)
    )
    
    total_breaths = len(peaks)
    
    # Statistical validity check: need at least 3 detected breath peaks (2 full cycles)
    # AND a minimum duration of at least 8.0s to avoid brittle extrapolation from a 5s window
    MIN_BREATHS_FOR_RATE = 3
    MIN_DURATION_FOR_RATE = 8.0
    
    if total_breaths < MIN_BREATHS_FOR_RATE or duration < MIN_DURATION_FOR_RATE:
        result["respiratory_rate_bpm"] = None
        result["total_breaths"] = total_breaths
        result["confidence"] = "insufficient_signal"
        if duration < MIN_DURATION_FOR_RATE:
            result["error"] = f"Insufficient clip duration ({duration:.1f}s, min {MIN_DURATION_FOR_RATE:.0f}s required for reliable rate calculation). Extrapolating {total_breaths} breaths from a short window yields high error."
        else:
            result["error"] = f"Only {total_breaths} breath(s) detected across {duration:.1f}s (min {MIN_BREATHS_FOR_RATE} breaths required). Insufficient periodic cycles to compute rate."
        if debug:
            result["debug"] = {
                "raw_signal": signal.tolist(),
                "normalized_signal": signal_normalized.tolist(),
                "filtered_signal": filtered_signal.tolist(),
                "peaks_indices": peaks.tolist(),
                "analysis_fps_exact": float(fps),
            }
        return result
    
    # Calculate RR from peak count over duration
    # Use the time span between first and last peak for more accuracy
    first_peak_time = peaks[0] / fps
    last_peak_time = peaks[-1] / fps
    peak_span = last_peak_time - first_peak_time
    
    if peak_span > 0:
        # (N-1) intervals between N peaks
        rr_bpm = (total_breaths - 1) / peak_span * 60.0
    else:
        rr_bpm = total_breaths / duration * 60.0
    
    result["respiratory_rate_bpm"] = round(rr_bpm, 1)
    result["total_breaths"] = total_breaths
    
    # Classify RR
    if rr_bpm < 12:
        result["rr_category"] = "bradypnea"
    elif rr_bpm <= 20:
        result["rr_category"] = "normal"
    else:
        result["rr_category"] = "tachypnea"
    
    # Confidence assessment:
    # High: >= 15s duration, >= 4 breaths, good tracking, plausible physiological bounds
    # Low / Medium: short duration or barely minimum breaths
    if roi_ratio >= 0.8 and total_breaths >= 4 and duration >= 15.0 and 6 <= rr_bpm <= 30:
        result["confidence"] = "high"
    elif roi_ratio >= 0.6 and total_breaths >= 3 and duration >= 8.0:
        result["confidence"] = "low (short window)"
    else:
        result["confidence"] = "low"
    
    if debug:
        result["debug"] = {
            "raw_signal": signal.tolist(),
            "analysis_fps_exact": float(fps),
            "normalized_signal": signal_normalized.tolist(),
            "filtered_signal": filtered_signal.tolist(),
            "peaks_indices": peaks.tolist(),
            "peak_times_seconds": (grid[0] + peaks / fps).tolist(),
            "peak_prominences": peak_properties.get("prominences", []).tolist() if hasattr(peak_properties.get("prominences", None), "tolist") else [],
            "roi_detection_rate": round(roi_ratio, 4),
            "grid_t0": float(grid[0]),
            "gray_signal_same_roi": gray_resampled.tolist(),
            "signal_std_before_filter": round(float(signal_std), 4),
        }
    
    return result


def classify_rr(rr_bpm):
    """Classify respiratory rate into clinical bands (adult resting).
    
    Standard adult resting ranges:
      < 12 bpm -> bradypnea (abnormally slow)
      12-20 bpm -> normal 
      > 20 bpm -> tachypnea (abnormally fast)
    
    Returns: (category_str, is_normal: bool)
    """
    if rr_bpm is None:
        return "unknown", False
    if rr_bpm < 12:
        return "bradypnea", False
    elif rr_bpm <= 20:
        return "normal", True
    else:
        return "tachypnea", False


if __name__ == "__main__":
    import sys
    import json
    
    if len(sys.argv) < 2:
        print("Usage: python respiratory_rate.py <video_path> [--debug]")
        print("\nThis module estimates respiratory rate from thermal video.")
        print("Provide a thermal video file (.mp4, .avi) of a face with visible nostrils.")
        sys.exit(1)
    
    video_path = sys.argv[1]
    do_debug = "--debug" in sys.argv
    
    print(f"Processing: {video_path}")
    print(f"Debug mode: {do_debug}")
    print()
    
    result = estimate_respiratory_rate(video_path, debug=do_debug)
    
    # Print results (exclude long arrays from console output)
    display = {}
    for k, v in result.items():
        if k == "debug":
            # Summarize debug info
            display["debug_keys"] = list(v.keys())
            display["debug_signal_length"] = len(v.get("raw_signal", []))
            display["debug_peaks_count"] = len(v.get("peaks_indices", []))
        else:
            display[k] = v
    
    print(json.dumps(display, indent=2))
