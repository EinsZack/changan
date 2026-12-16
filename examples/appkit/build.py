"""Turn wizard source into a CPU ARM64 OCI without executing third-party code."""
import ast
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from app.generic_registry import normalize
from app.generic_tasks import _schema_value
from examples.superres.build import encode, put, layer, OCI

HERE=Path(__file__).resolve().parent

def require(ok, message):
    if not ok:
        raise ValueError(message)


def package(source):
    helpers={n:(HERE/n).read_bytes() for n in ('Dockerfile','runner.py','requirements.txt')}
    helpers['photo_bundle.py']=(ROOT/'workers/photo_bundle.py').read_bytes()
    with zipfile.ZipFile(source) as z:
        names=z.namelist()
        require(2<=len(names)<=32 and len(names)==len(set(n.lower() for n in names)), '文件重复或数量不对')
        require(sum(i.file_size for i in z.infolist())<=65*1024**2, '交接包过大')
        for name in names:
            if name in helpers:
                require(z.read(name)==helpers[name], '模板文件已修改，需单独审核：'+name)
                continue
            require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}\.(py|onnx|json|txt|npy|npz|csv)',name) and
                    name.lower() not in {'runner.py','photo_bundle.py','application.json'}, '不接受文件名 '+name)
        require({'algorithm.py','draft.json'}<=set(names), '缺少 algorithm.py 或 draft.json')
        files={n:z.read(n) for n in names if n not in helpers}
    for name,b in files.items():
        if name.endswith('.py'):
            compile(b,name,'exec')
    tree=ast.parse(files['algorithm.py'])
    hooks=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('process_image','process_batch')]
    require(len(hooks)==1, '请只保留一个 process_image 或 process_batch')
    hook=hooks[0]
    require(len(hook.args.args)==(2 if hook.name=='process_image' else 3), '入口参数数量不符')
    spec=json.loads(files['draft.json'])
    require(re.fullmatch('[a-z][a-z0-9-]{0,46}[a-z0-9]',spec['id']) and '--' not in spec['id'], '请使用助手生成的 ID')
    require(len(spec['version'])<=32 and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',spec['version']), '版本号格式错误')
    require(spec['command']==['python3','-u','/opt/app/runner.py'] and spec['args']==[] and spec['status']=='DRAFT' and spec['architecture']=='arm64','请使用助手原始入口、状态与架构')
    policy=spec['resource_policy']
    require(policy['backend']=='cpu' and policy['min_gpu_count']==0 and policy['max_output_bytes']<=64*1024**2,'基础环境仅支持 CPU 和至多 64 MiB 成果')
    ins=spec['input_schema'];out=spec['output_schema']
    require(set(ins['properties'])=={'input_data'} and ins['required']==['input_data'] and ins['properties']['input_data']['format']=='dataset' and ins['properties']['input_data']['type']=='string','请保留 input_data 数据集')
    require(out['files']=={'outputs.zip':'results','result.json':'summary'} and set(out['required'])==set(out['files']),'请保留两个标准成果')
    fields=spec['parameter_schema']['properties']
    require(set(fields)==set(spec['parameter_schema']['required']),'所有可调参数应列入 required')
    for key,p in fields.items():
        _schema_value(p,p['default'],key)
    for node in ast.walk(tree):
        if isinstance(node,ast.Subscript) and isinstance(node.value,ast.Name) and node.value.id=='params' and isinstance(node.slice,ast.Constant):
            require(node.slice.value in fields, f'参数未声明：{node.slice.value}')
    files['runner.py']=(HERE/'runner.py').read_bytes()
    files['photo_bundle.py']=(ROOT/'workers/photo_bundle.py').read_bytes()
    return spec,files


def build(source,base,output):
    spec,files=package(source)
    lock=json.loads((ROOT/'examples/superres/lock.json').read_text())
    with tarfile.open(base) as src, tarfile.open(output,'x') as dest:
        def read(d):
            b=src.extractfile('blobs/'+d['digest'].replace(':','/')).read()
            require('sha256:'+hashlib.sha256(b).hexdigest()==d['digest'],'基础层摘要错误')
            return b
        def add(b,kind):
            sha=hashlib.sha256(b).hexdigest()
            put(dest,'blobs/sha256/'+sha,b)
            return dict(digest='sha256:'+sha, size=len(b), mediaType=OCI+kind)
        desc=json.load(src.extractfile('index.json'))['manifests'][0]
        require(desc['digest']==lock['base_oci'],'请用原版 CPU 基础镜像')
        manifest=json.loads(read(desc))
        config=json.loads(read(manifest['config']))
        layers=manifest['layers'][:5]
        for entry in layers:
            put(dest,'blobs/'+entry['digest'].replace(':','/'),read(entry))
        data=layer(('opt/app/'+k,files[k]) for k in sorted(files))
        layers.append(add(gzip.compress(data,compresslevel=6,mtime=0),'layer.v1.tar+gzip'))
        config['config'].update(WorkingDir='/opt/app',Cmd=spec['command'])
        config['rootfs']['diff_ids']=config['rootfs']['diff_ids'][:5]+['sha256:'+hashlib.sha256(data).hexdigest()]
        manifest.update(config=add(encode(config),'config.v1+json'),layers=layers)
        entry=add(encode(manifest),'manifest.v1+json')
        entry['platform']=dict(os='linux', architecture='arm64')
        put(dest,'index.json',encode(dict(schemaVersion=2, manifests=[entry])))
        put(dest,'oci-layout',encode({'imageLayoutVersion':'1.0.0'}))
    spec['image']='192.168.50.104:5500/changan/'+spec['id']+'@'+entry['digest']
    norm=normalize(spec)
    require(all(norm[k]==v for k,v in spec.items()),'配置与平台规范化结果不一致')
    output.with_suffix('.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2)+'\n')
    print('构建与登记规则校验通过：',spec['image'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--base',type=Path,default=ROOT/'tmp/sr/kit/01_image/photo-sr-x3.tar')
    args=p.parse_args()
    build(args.source,args.base,args.output)
