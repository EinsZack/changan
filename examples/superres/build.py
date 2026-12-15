"""Build a linux/arm64 OCI tar on the development server, without Docker."""
import argparse
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile
import zipfile

HERE = Path(__file__).resolve().parent
OCI = 'application/vnd.oci.image.'


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), sort_keys=True).encode()


def put(tar, name, data, mode=0o644):
    item = tarfile.TarInfo(name)
    item.size, item.mode = len(data), mode
    tar.addfile(item, io.BytesIO(data))


def layer(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w') as tar:
        for name, data in files:
            put(tar, name, data)
    return buf.getvalue()


def dependencies(wheels, lock):
    for row in lock['wheels']:
        path = wheels/row['file']
        if sha256(path.read_bytes()).hexdigest() != row['sha256']:
            raise ValueError(path.name)
        with zipfile.ZipFile(path) as z:
            for name in sorted(z.namelist()):
                if not name.endswith('/'):
                    yield 'usr/local/lib/python3.12/site-packages/'+name, z.read(name)


def base_layers(path, lock):
    if path.is_dir():
        for i, expected in enumerate(lock['python']):
            data = (path/str(i)).read_bytes()
            if sha256(data).hexdigest() != expected:
                raise ValueError(f'Bad Python layer {i}')
            yield data
        yield layer(dependencies(path/'wheels', lock))
    else:
        # The offline kit carries all five dependency layers inside the distributed OCI.
        with tarfile.open(path) as tar:
            def blob(d):
                data = tar.extractfile('blobs/'+d['digest'].replace(':','/')).read()
                if 'sha256:'+sha256(data).hexdigest() != d['digest']:
                    raise ValueError('OCI checksum error')
                return data
            index = json.load(tar.extractfile('index.json'))
            desc = index['manifests'][0]
            if desc['digest'] != lock['base_oci']:
                raise ValueError('Use the original kit image as the base')
            for item in json.loads(blob(desc))['layers'][:5]:
                yield gzip.decompress(blob(item))


def build(base, output):
    lock = json.loads((HERE/'lock.json').read_text())
    if sha256((HERE/'model.onnx').read_bytes()).hexdigest() != lock['model']:
        raise ValueError('Incorrect model file')
    layers, ids = [], []
    with tarfile.open(output, 'x') as tar:
        def blob(data, kind):
            digest = sha256(data).hexdigest()
            put(tar, 'blobs/sha256/'+digest, data)
            return dict(mediaType=OCI+kind, digest='sha256:'+digest, size=len(data))
        def add(data):
            ids.append('sha256:'+sha256(data).hexdigest())
            layers.append(blob(gzip.compress(data, compresslevel=6, mtime=0), 'layer.v1.tar+gzip'))
        for data in base_layers(base, lock):
            add(data)
        add(layer(('opt/sr/'+name, (HERE/name).read_bytes()) for name in
                  ('main.py','photo_bundle.py','model.onnx','LICENSE-models','SOURCES.txt')))
        runtime = dict(architecture='arm64', os='linux', rootfs=dict(type='layers',diff_ids=ids),
                       config=dict(User='10001:10001', WorkingDir='/opt/sr',
                                   Env=['PATH=/usr/local/bin:/usr/bin:/bin','OPENBLAS_NUM_THREADS=1',
                                        'PYTHONDONTWRITEBYTECODE=1','LANG=C.UTF-8'],
                                   Cmd=['python3','-u','/opt/sr/main.py']))
        config = blob(encode(runtime), 'config.v1+json')
        desc = blob(encode(dict(schemaVersion=2, mediaType=OCI+'manifest.v1+json',
                                config=config, layers=layers)), 'manifest.v1+json')
        desc['platform'] = dict(architecture='arm64', os='linux')
        put(tar,'index.json',encode(dict(schemaVersion=2, manifests=[desc])))
        put(tar,'oci-layout',encode({'imageLayoutVersion':'1.0.0'}))
    app = json.loads((HERE/'application.json').read_text())
    app['image'] = '192.168.50.104:5500/changan/photo-sr-x3@'+desc['digest']
    output.with_suffix('.json').write_text(json.dumps(app, ensure_ascii=False, indent=2)+'\n')
    print(app['image'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.base, args.output)
