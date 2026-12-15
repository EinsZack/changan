"""Optional command-line equivalent after registration. Never edits an application."""
import argparse
import json
from pathlib import Path
import time
import zipfile
import cv2
import httpx
import numpy as np
from results import check, fetch, sha

ap=argparse.ArgumentParser()
ap.add_argument('source',type=Path)
ap.add_argument('--quality',type=int,default=95)
ap.add_argument('--node',choices=['thor1','thor2','thor3'])
ap.add_argument('--verify-app',action='store_true',help='使用验收登记而非个人练习登记')
ap.add_argument('--out',type=Path,default=Path.home()/'Downloads'/'SR-results')
args=ap.parse_args()
app=json.loads((Path(__file__).resolve().parents[1]/'02_register/photo-sr-x3.json').read_text())
if args.verify_app:
    app['id']='verify-photo-sr-x3'
check(70<=args.quality<=100,'quality 范围为 70–100')
with zipfile.ZipFile(args.source) as z:
    check(1<=len(z.namelist())<=8,'请使用随包输入或 pack.py 的输出')
    for i in z.infolist():
        check(i.filename.startswith('images/') and i.filename.endswith('.jpg') and 0<i.file_size<=8*1024**2,'输入格式不符合，请用 pack.py 生成')
        image=cv2.imdecode(np.frombuffer(z.read(i),np.uint8),cv2.IMREAD_COLOR)
        check(image is not None and max(image.shape[:2])<=768,'图片损坏或长边超过 768')
with httpx.Client(base_url='http://127.0.0.1:8310',trust_env=False,timeout=60) as c:
    r=c.get('/api/generic-applications/'+app['id']+'/'+app['version'])
    check(r.status_code==200 and r.json()['status']=='ENABLED','请先在通用应用页登记并启用 '+app['id'])
    check(all(r.json()[k]==app[k] for k in ('image','command','args','input_schema','parameter_schema','output_schema','resource_policy')),'已登记版本与随包契约不一致')
    raw=args.source.read_bytes()
    dataset=c.post('/api/datasets?generic=true',files={'file':(args.source.name,raw)}).raise_for_status().json()
    check(dataset['sha256']==sha(raw),'输入上传摘要不匹配')
    body=dict(task_type='generic',application_id=app['id'],application_version=app['version'],
              name='照片超分 · '+args.source.name[:80], inputs={'input_data':dataset['id']},
              parameters={'quality':args.quality}, scheduler_algorithm='resource_aware',
              resources=dict(backend='cpu',min_memory_mb=4096,workspace_gb=16,node_ids=[args.node] if args.node else []))
    nodes=c.post('/api/scheduling/candidates',json={'params':body}).raise_for_status().json()['candidates']
    check(any(n['eligible'] for n in nodes),str([(n['node_id'],n['reasons']) for n in nodes]))
    task=c.post('/api/tasks',json=body).raise_for_status().json()['id']
    print('http://127.0.0.1:8310/pool/console?page=detail&task='+task,flush=True)
    for _ in range(150):
        state=c.get('/api/tasks/'+task).raise_for_status().json()['status']
        if state=='SUCCEEDED':
            break
        check(state not in ('FAILED','TIMED_OUT','CANCELED'),state+' 请查看网页执行信息与事件')
        time.sleep(2)
    else:
        raise SystemExit('停止轮询，不会取消任务。请在网页查看，成功后用 results.py 下载。')
fetch(task,args.source,args.out)
