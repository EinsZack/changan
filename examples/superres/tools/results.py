"""Download only the two registered outputs. Validate the bytes and decoded images."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile
import cv2
import httpx
import numpy as np


def check(condition, message):
    if not condition:
        raise SystemExit('未通过：'+message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def size(data):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    check(img is not None, '图片无法解码')
    return list(img.shape[:2][::-1])


def verify(folder, source):
    report = json.loads((folder/'result.json').read_text())
    check(report['scale']==3 and report['model_sha256']=='85f36ff88cc504a24af5e0602148bc56a8aa09a58eca8c0da2756f3e8186035e','模型或倍率不一致')
    check(sha(source.read_bytes())==report['input_sha256'], '请指定本次真正上传的 ZIP')
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(folder/'superres.zip') as dst:
        rows=report['images']
        names=src.namelist()
        check(len(names)==len(dst.namelist())==report['count']==len(rows) and 1<=len(rows)<=8,'张数不一致')
        check(sorted(names)==sorted(r['source'] for r in rows),'输入文件列表不一致')
        check(sorted(dst.namelist())==sorted(r['name'] for r in rows),'输出文件列表不一致')
        for row in rows:
            original=src.read(row['source'])
            data=dst.read(row['name'])
            check(sha(data)==row['sha256'], '图片摘要 '+row['name'])
            w,h=size(original)
            check([w,h]==row['input_wh'] and [3*w,3*h]==row['output_wh']==size(data), '尺寸 '+row['name'])
            print(row['name'],f'{w}×{h} → {3*w}×{3*h}')
    print('通过：',len(rows),'张；宽高均为 3 倍；JPEG 质量',report['quality'])
    return report


def fetch(task, source, output):
    check(re.fullmatch('task_[a-f0-9]{16}',task), '请复制以 task_ 开头的完整任务 ID')
    with httpx.Client(base_url='http://127.0.0.1:8310',trust_env=False,timeout=90) as c:
        path='/api/tasks/'+task
        t=c.get(path).raise_for_status().json()
        check(t['status']=='SUCCEEDED','当前状态 '+t['status']+'，成功后再执行')
        result=t['result']
        check(t['metadata']['input']['sha256']==sha(source.read_bytes()), '任务输入与提供的 ZIP 不一致')
        folder=output/task
        check(not folder.exists(),'输出目录已存在，请改用 --out 指定其他父目录')
        items=result['artifacts']
        check(sorted(i['name'] for i in items)==['result.json','superres.zip'],'非本教程的两件成果')
        data={}
        for item in items:
            name=item['name']
            check(item['url']==path+'/artifacts/'+result['attempt_id']+'/'+name,'下载路径不匹配')
            b=c.get(item['url']).raise_for_status().content
            check(len(b)==item['bytes'] and sha(b)==item['sha256'],'平台成果摘要 '+name)
            data[name]=b
        folder.mkdir(parents=True)
        for name,b in data.items():
            (folder/name).write_bytes(b)
        report=verify(folder,source)
        check(report['quality']==t['params']['parameters'].get('quality',95),'参数未生效')
        receipt={k:result[k] for k in ('task_id','application_id','application_version','actual_node','attempt_id','artifacts')}
        receipt.update(image=t['metadata']['application']['image'],status=t['status'])
        (folder/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print(result['actual_node'],'→',folder.resolve())


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('source',type=Path,help='提交时用的输入 ZIP')
    choice=ap.add_mutually_exclusive_group(required=True)
    choice.add_argument('--task',help='从平台按任务 ID 下载并核验')
    choice.add_argument('--local',type=Path,help='已下载的两个原名成果所在文件夹')
    ap.add_argument('--out',type=Path,default=Path.home()/'Downloads'/'SR-results')
    args=ap.parse_args()
    if args.task:
        fetch(args.task,args.source,args.out)
    else:
        verify(args.local,args.source)
