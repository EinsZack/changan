"""Run from kit root. The reference photos are supplied in the offline kit."""
import zipfile
from pathlib import Path
import cv2

root = Path('04_photos')
blurred = root/'blurred'
blurred.mkdir(parents=True, exist_ok=True)
Path('03_inputs').mkdir(exist_ok=True)
paths = []
for name in ('chelsea','coffee','camera'):
    original = cv2.imread(str(root/'reference'/(name+'.png')))
    h, w = original.shape[:2]
    img = cv2.GaussianBlur(original[:h//3*3, :w//3*3], (5,5), 1.05)
    img = cv2.resize(img, (w//3, h//3), interpolation=cv2.INTER_AREA)
    path = blurred/(name+'.jpg')
    if not cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 86]):
        raise RuntimeError(path)
    paths.append(path)
for filename, batch in [('single.zip', paths[:1]), ('batch.zip', paths)]:
    with zipfile.ZipFile(Path('03_inputs')/filename, 'w') as z:
        for p in batch:
            z.writestr(zipfile.ZipInfo('images/'+p.name), p.read_bytes())
