"""Mac operator tool: send a reviewed source ZIP for a remote ARM64 build and publish, without registering it."""
import argparse
import json
import re
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path
import httpx

ROOT=Path.home()/'code/changanPlatform'
REMOTE='/root/projects/changan-orchestrator'
HOST='root@10.13.0.9'
REG='https://192.168.50.104:5500'
CA=ROOT/'certs/registry.crt'
SSH=['ssh','-p','22031',HOST]
SCP=['scp','-q','-P','22031']


def run(args):
    return subprocess.check_output(args,text=True).strip()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('zip',type=Path)
    parser.add_argument('--out',type=Path,default=Path.home()/'Downloads'/'AppKit-Releases')
    parser.add_argument('--publish',action='store_true')
    args=parser.parse_args()
    if not args.zip.is_file() or args.zip.stat().st_size>68*1024**2:
        raise SystemExit('请选择已审阅的助手 ZIP（文件不超过 68 MiB）')
    work=run(SSH+[f'mktemp -d {REMOTE}/tmp/appkit.XXXXXXXX'])
    if not re.fullmatch(REMOTE+r'/tmp/appkit\.[0-9A-Za-z]{8}',work):
        raise SystemExit('远程目录不匹配')
    print('服务器构建目录：',work,flush=True)
    subprocess.run(SCP+[str(args.zip.resolve()),HOST+':'+work+'/source.zip'],check=True)
    subprocess.run(SSH+[f'cd {REMOTE} && /root/miniforge3/envs/changan-orchestrator/bin/python examples/appkit/build.py {work}/source.zip {work}/image.tar'],check=True)
    args.out.mkdir(parents=True,exist_ok=True)
    target=Path(tempfile.mkdtemp(prefix='release-',dir=args.out))
    for name in ['image.json','image.tar']:
        subprocess.run(SCP+[HOST+':'+work+'/'+name,str(target/name)],check=True)
    spec=json.loads((target/'image.json').read_text())
    print('Mac 发布目录：',target,flush=True)
    if not args.publish:
        print('仅构建检查；加 --publish 才会发布并生成正式配置。')
        return
    aid,version=spec['id'],spec['version']
    repo='changan/'+aid
    with httpx.Client(base_url='http://127.0.0.1:8310',trust_env=False) as api:
        r=api.get('/api/generic-applications/'+aid+'/'+version)
        if r.status_code==200:
            raise SystemExit('同 ID 同版本已登记，停止。更换版本再发布。')
        if r.status_code!=404:
            r.raise_for_status()
    with httpx.Client(base_url=REG,verify=ssl.create_default_context(cafile=str(CA)),trust_env=False) as reg:
        endpoint='/v2/'+repo+'/manifests/'+version
        headers={'Accept':'application/vnd.oci.image.manifest.v1+json'}
        r=reg.head(endpoint,headers=headers)
        if r.status_code==200 and r.headers.get('docker-content-digest')!=spec['image'].split('@')[1]:
            raise SystemExit('镜像标签已被其他内容使用，请升级应用版本。')
        if r.status_code not in (200,404):
            r.raise_for_status()
        response=run([sys.executable,str(ROOT/'current/scripts/publish_oci_archive.py'),str(target/'image.tar'),REG,repo,version,'--ca-cert',str(CA)])
        ref=json.loads(response)['reference']
        digest=reg.head(endpoint,headers=headers).raise_for_status().headers.get('docker-content-digest')
        if spec['image']!=ref or digest!=ref.split('@')[1]:
            raise SystemExit('仓库返回的摘要与构建结果不一致')
    (target/'application.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2)+'\n')
    print('已发布，未登记。请导入：',target/'application.json')
    print(ref)


if __name__=='__main__':
    main()
