"""Platform v1: verified ZIP + parameters -> user function -> outputs.zip + result.json."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile

os.environ['OPENCV_IO_MAX_IMAGE_PIXELS'] = '16000000'
import cv2
import numpy as np
from photo_bundle import photos


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(work, module, config):
    src, out = work/'input'/'input_data', work/'output'
    out.mkdir(parents=True, exist_ok=True)
    fields = config['parameter_schema']['properties']
    params = {k: v['default'] for k, v in fields.items()}
    params.update(json.loads((work/'input.json').read_text(encoding='utf-8'))['parameters'])
    originals = {}
    cv2.setNumThreads(2)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        folder = Path(scratch)
        inputs, results = folder/'in', folder/'out'
        inputs.mkdir()
        results.mkdir()
        with zipfile.ZipFile(src) as z:
            items = photos(z, min_count=1)
            if len(items)>32 or sum(i.file_size for i in items)>128*1024**2:
                raise ValueError('模板限 1–32 张，JPEG 合计不超过 128 MiB')
            for n, item in enumerate(items, 1):
                name = f'{n:03}.jpg'
                originals[name] = item.filename
                (inputs/name).write_bytes(z.read(item))
        if hasattr(module, 'process_batch'):
            module.process_batch(inputs, results, params)
        else:
            for path in sorted(inputs.iterdir()):
                image = cv2.imread(str(path), cv2.IMREAD_COLOR)
                if image is None:
                    raise ValueError('无法解码 '+path.name)
                result = module.process_image(image, params)
                if not isinstance(result, np.ndarray) or result.dtype != np.uint8 or not result.size:
                    raise TypeError('process_image 需要返回非空 uint8 图片数组')
                if not cv2.imwrite(str(results/(path.stem+'.png')), result):
                    raise ValueError('无法写入 PNG')
        paths = sorted(results.iterdir())
        if not 1 <= len(paths) <= 128:
            raise ValueError('请直接在输出目录写入 1–128 个文件')
        for path in paths:
            if path.is_symlink() or not path.is_file() or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,119}',path.name) or not path.stat().st_size:
                raise ValueError('请使用非空普通文件和英文文件名：'+path.name)
        budget = config['resource_policy']['max_output_bytes']
        if sum(p.stat().st_size for p in paths)>budget:
            raise ValueError('输出合计过大，请拆小批次')
        with zipfile.ZipFile(out/'outputs.zip', 'w') as dest:
            for path in paths:
                dest.writestr(zipfile.ZipInfo(path.name),path.read_bytes())
        summary = dict(input_count=len(items),output_count=len(paths),sources=originals,
                       parameters=params,outputs=[p.name for p in paths],input_sha256=sha(src))
        (out/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    files = [dict(name=f.name,bytes=f.stat().st_size,sha256=sha(f)) for f in (out/'outputs.zip',out/'result.json')]
    if sum(f['bytes'] for f in files)>budget:
        raise ValueError('压缩包和报告合计超过成果配额')
    return files


def main(work):
    out = work/'output'
    out.mkdir(exist_ok=True,parents=True)
    files = []
    try:
        import algorithm
        config=json.loads(Path(__file__).with_name('draft.json').read_text(encoding='utf-8'))
        files = run(work, algorithm, config)
    finally:
        # An empty list on failure wakes the agent but cannot pass required-file checks.
        temp = out/'manifest.tmp'
        temp.write_text(json.dumps({'files':files}),encoding='utf-8')
        temp.replace(out/'manifest.json')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--work',type=Path,default=Path('/work'))
    main(parser.parse_args().work)
