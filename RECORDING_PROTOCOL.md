# Thermal RR recording protocol (draft v0.1)

**Why we're re-recording:** the 24 clips from 23 Nov couldn't be used to validate respiratory rate (`result/flir_dataset_validation/diag/DIAGNOSIS.md`). The colour scale rescaled frame by frame, there was no reference count of breaths, and the camera looked up at the face from below. This protocol fixes each of those.

## Before recording: camera app settings
Check each of these once and write down what the app actually offers.

1. **Lock the temperature range.** Look for a manual or locked span ("Lock span", "Manual range" or similar). Set it to about 28–38 °C and leave it there for the whole session, so the colours don't rescale to the scene on every frame. *If the app has no lock, note that on the log sheet.*
2. **Export native or radiometric video if the app can.** Use a FLIR-native or radiometric export, not a screen recording. If only a normal video export exists, use the highest-quality setting.
3. **Use a greyscale palette.** Choose "white-hot" if it's available. Turn off the edge overlay ("MSX" or edge enhancement) if the app allows it.
4. **Check the frame rate after recording.** Before running the session, record one 10 s test clip and send it for a frame-timing check. We're looking for no gaps longer than 0.5 s, especially at the start.

## Setup
- **Mount the camera on a tripod or fixed holder.** It should be at face height, looking straight at the face. Don't hold it, and don't film from below the chin.
- **Distance:** about 50–70 cm. Frame the face so it fills about half the frame height, with both nostrils and the upper lip clearly visible.
- **Background:** a plain wall. Fans, AC vents and heaters must be **switched off**. A pedestal fan is visible in the 23 Nov clips, and moving air across the face hides breathing.
- **Reference object:** keep one object at room temperature, about 5 × 5 cm (for example a matte card), fixed in a corner of the frame. It lets us check afterwards whether the colours stayed stable.
- **Subject:** seated, back supported, head still, mouth closed, breathing through the nose. Rest for 2 minutes before the first clip.

## Clips to record (per subject)
Record each clip for **60 seconds** without stopping.

| # | Condition | How |
|--|--|--|
| 1 | Paced breathing at 8 bpm | Breathe in time with a metronome app: in on one beat, out on the next |
| 2 | Paced breathing at 12 bpm | Same |
| 3 | Paced breathing at 16 bpm | Same |
| 4 | Paced breathing at 20 bpm | Same |
| 5 | Natural breathing | No metronome; subject breathes normally |
| 6 | Breath-hold check (optional, only if comfortable) | Breathe normally for 20 s, hold the breath for up to 15 s, then breathe normally again |

- Shuffle the order of clips 1–4 for each subject.
- Rest for about 1 minute between clips.
- Clip 6 checks the method: the rhythm should disappear during the hold.

## Reference count (for every clip)
- **A second person hand-counts breaths** over the full 60 s, watching the chest or shoulders. Write the count on the log sheet straight away.
- For the paced clips, also record the metronome rate that was set.
- **Optional:** if a chest belt or pulse oximeter is available, record it at the same time and note its start time.

## Log sheet (one row per clip)
Record these for each clip:
- Subject ID (no names)
- Clip number and condition
- Metronome rate
- Hand-counted breaths
- Start time
- Distance
- Locked range used (yes/no, and the values)
- Export type
- Room temperature
- Any problems (movement, coughing, talking)

## Quality checks before analysis
Check every clip for:
- **Frame timing:** no gaps longer than 0.5 s.
- **Stable colours:** the reference object's colour stays stable (in-band SD well below the ROI's).
- **Face position:** the face stays in frame the whole time.

Re-record any clip that fails a check, rather than fixing it in processing.
