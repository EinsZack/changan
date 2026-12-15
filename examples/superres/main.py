"""Standalone CPU photo x3 batch job. The sidecar handles all network I/O."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import zipfile

os.environ['OPENCV_IO_MAX_IMAGE_PIXELS'] = '1048576'
import cv2
import numpy as np
from photo_bundle import photos

MODEL = Path(__file__).with_name('model.onnx')
MODEL_SHA = '85f36ff88cc504a24af5e0602148bc56a8aa09a58eca8c0da2756f3e8186035e'


def restore(image, net):
    """224 px input, discard 16 px of context on each side to avoid seams."""
    h, w = image.shape[:2]
    y, cr, cb = cv2.split(cv2.cvtColor(image, cv2.COLOR_BGR2YCrCb))
    step, pad = 192, 16
    src = cv2.copyMakeBorder(y, pad, pad + (-h) % step, pad, pad + (-w) % step,
                             cv2.BORDER_REFLECT_101)
    dst = np.empty((3*h, 3*w), np.uint8)
    for i in range(0, h, step):
        for j in range(0, w, step):
            tile = src[i:i+224, j:j+224].astype(np.float32) / 255
            net.setInput(tile[None, None])
            prediction = net.forward()[0, 0]
            window = dst[3*i:3*(i+step), 3*j:3*(j+step)]
            dy, dx = window.shape
            window[:] = np.clip(np.rint(255 * prediction[48:48+dy, 48:48+dx]), 0, 255)
    colors = [cv2.resize(c, (3*w, 3*h), interpolation=cv2.INTER_CUBIC) for c in (cr, cb)]
    return cv2.cvtColor(cv2.merge([dst, *colors]), cv2.COLOR_YCrCb2BGR)


def run(work):
    cv2.setNumThreads(2)
    quality = json.loads((work/'input.json').read_text())['parameters'].get('quality', 95)
    if type(quality) is not int or not 70 <= quality <= 100:
        raise ValueError('quality must be an integer from 70 to 100')
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != MODEL_SHA:
        raise ValueError('Unexpected model digest')
    net = cv2.dnn.readNetFromONNX(str(MODEL))
    out = work/'output'
    out.mkdir(exist_ok=True)
    rows = []
    bundle = work/'input'/'input_data'
    with zipfile.ZipFile(bundle) as z, zipfile.ZipFile(out/'superres.zip', 'w') as dest:
        entries = photos(z, min_count=1)
        if len(entries) > 8:
            raise ValueError('Use 1 to 8 photos')
        for idx, entry in enumerate(entries, 1):
            image = cv2.imdecode(np.frombuffer(z.read(entry), np.uint8), cv2.IMREAD_COLOR)
            if image is None or max(image.shape[:2]) > 768:
                raise ValueError('Invalid JPEG or long side above 768 px')
            h, w = image.shape[:2]
            result = restore(image, net)
            ok, encoded = cv2.imencode('.jpg', result, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if not ok:
                raise RuntimeError('JPEG encoding failed')
            name = f'{idx:02d}_{PurePosixPath(entry.filename).stem}_x3.jpg'
            dest.writestr(zipfile.ZipInfo(name), encoded.tobytes())
            rows.append(dict(source=entry.filename, name=name, input_wh=[w,h], output_wh=[3*w,3*h],
                             sha256=hashlib.sha256(encoded).hexdigest()))
            print(name, w, h, '->', 3*w, 3*h, flush=True)
    with bundle.open('rb') as src:
        input_sha = hashlib.file_digest(src, 'sha256').hexdigest()
    report = dict(scale=3, quality=quality, count=len(rows), images=rows, model_sha256=MODEL_SHA,
                  input_sha256=input_sha)
    (out/'result.json').write_text(json.dumps(report, indent=2))
    files = []
    for name in ('superres.zip', 'result.json'):
        with (out/name).open('rb') as stream:
            files.append(dict(name=name, bytes=(out/name).stat().st_size,
                              sha256=hashlib.file_digest(stream, 'sha256').hexdigest()))
    tmp = out/'manifest.tmp'
    tmp.write_text(json.dumps({'files': files}))
    tmp.replace(out/'manifest.json')


if __name__ == '__main__':
    root = Path('/work')
    try:
        run(root)
    except Exception:
        # Wake the uploader on error: an empty list fails required-output validation.
        tmp = root/'output'/'failed.tmp'
        tmp.write_text('{"files":[]}')
        tmp.replace(root/'output'/'manifest.json')
        raise
