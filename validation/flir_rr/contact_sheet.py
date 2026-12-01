import sys, os, glob, cv2, numpy as np
fdir, out, suffix, pattern, cols = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
files = sorted(glob.glob(os.path.join(fdir, pattern + suffix + ".jpg")))
TW, TH, LAB = 300, 400, 44
rows = -(-len(files) // cols)
sheet = np.full((rows * (TH + LAB), cols * TW, 3), 255, np.uint8)
for k, p in enumerate(files):
    im = cv2.resize(cv2.imread(p), (TW, TH), interpolation=cv2.INTER_AREA)
    r, c = divmod(k, cols); y, x = r * (TH + LAB), c * TW
    sheet[y:y + TH, x:x + TW] = im
    cv2.rectangle(sheet, (x, y), (x + TW - 1, y + TH - 1), (255, 255, 255), 2)
    lab = os.path.basename(p).replace(suffix + ".jpg", "")
    cv2.putText(sheet, f"{k+1}. {lab[5:]}", (x + 8, y + TH + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2, cv2.LINE_AA)
cv2.imwrite(out, sheet); print(out, sheet.shape, len(files))
