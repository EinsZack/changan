"""Pack JPEG or PNG photos from one folder; originals are never edited."""
from pathlib import Path
import sys
import zipfile
import cv2

if len(sys.argv) != 3:
    raise SystemExit('用法：pack.py 照片文件夹 输出.zip')
folder, output = map(Path, sys.argv[1:])
files = sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith('.')
               and p.suffix.lower() in ('.jpg','.jpeg','.png'))
if not 1 <= len(files) <= 8:
    raise SystemExit('请在文件夹第一层放 1–8 张 JPEG 或 PNG。HEIC 请先在预览中导出为 JPEG。')
if output.exists() or output.suffix.lower() != '.zip':
    raise SystemExit('请使用未占用的 .zip 文件名，避免覆盖已有文件。')
packed = []
for i, p in enumerate(files,1):
    img = cv2.imread(str(p))
    if img is None:
        raise SystemExit('无法解码：'+p.name)
    h,w = img.shape[:2]
    if max(h,w)>768:
        ratio = 768/max(h,w)
        img = cv2.resize(img,(max(1,round(w*ratio)),max(1,round(h*ratio))),interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode('.jpg',img,[cv2.IMWRITE_JPEG_QUALITY,96])
    if not ok:
        raise SystemExit('编码失败：'+p.name)
    name = f'images/photo_{i:02d}.jpg'
    packed.append((name,buf.tobytes()))
    print(p.name,'→',name, img.shape[1], '×',img.shape[0])
with zipfile.ZipFile(output,'x') as z:
    for name,data in packed:
        z.writestr(zipfile.ZipInfo(name),data)
print('请上传',output.resolve())
