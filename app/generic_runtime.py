"""Generic batch-job runtime protocol.

A registered application supplies its immutable image and argv. The platform supplies:
- /run/task/payload.json (frozen task contract)
- /work/input/<role> (downloaded and checksum-verified input datasets)
- /work/output (application output directory)

The application must write /work/output/manifest.json with a JSON object containing
`files`: [{"name": "...", "bytes": N, "sha256": "..."}]. A platform sidecar uploads
those files and posts the validated completion event.
"""
from __future__ import annotations
import asyncio, hashlib, os, time
from . import db
from .config import DATA, TERMINAL
from .generic_registry import get


def app_from_attempt(a):
    return db.loads(a.get('workload'), {}).get('application') or db.loads(db.query('SELECT metadata FROM tasks WHERE id=?',(a['task_id'],),one=True)['metadata']).get('application',{})


def _sha(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def validate_result(a, w, result, *, verify_content=False):
    if not isinstance(result, dict): raise ValueError('通用成果结果必须是对象')
    checks={'attempt_id':a['id'],'task_id':a['task_id'],'segment_id':a['segment_id'],'actual_node':a['node_id'],'pod_uid':w.get('pod_uid')}
    if any(result.get(k)!=v for k,v in checks.items()): raise ValueError('通用成果来源标识不一致')
    if result.get('application_id') != w.get('public_id') or result.get('application_version') != w.get('public_version'):
        raise ValueError('通用成果应用身份不一致')
    schema=w.get('output_schema',{}); files=schema.get('files',{}); required=set(schema.get('required',files))
    items=result.get('artifacts')
    if not isinstance(items,list) or not items: raise ValueError('缺少通用成果清单')
    seen=set(); total=0; out=[]
    for item in items:
        if not isinstance(item,dict): raise ValueError('成果清单格式无效')
        name=item.get('name'); size=item.get('bytes'); digest=item.get('sha256')
        if name not in files or name in seen or not isinstance(size,int) or size<=0 or not isinstance(digest,str) or len(digest)!=64: raise ValueError('成果文件名、大小或摘要无效')
        path=DATA/'tasks'/a['task_id']/a['id']/name
        stored=db.query('SELECT bytes,sha256 FROM artifacts WHERE attempt_id=? AND name=?',(a['id'],name),one=True)
        if not stored or stored['bytes']!=size or stored['sha256']!=digest or not path.is_file() or path.stat().st_size!=size: raise ValueError('成果未持久化或摘要不一致')
        if verify_content and _sha(path)!=digest: raise ValueError('成果内容摘要不一致')
        seen.add(name); total+=size; out.append({'name':name,'role':files[name],'bytes':size,'sha256':digest,'url':f"/api/tasks/{a['task_id']}/artifacts/{a['id']}/{name}"})
    if not required <= seen: raise ValueError('必要通用成果不完整')
    if total > int(w.get('resource_policy',{}).get('max_output_bytes',16*1024**3)): raise ValueError('成果总大小超过登记配额')
    return {**result,'artifacts':out,'output_roles':files,'execution_mode':'batch_job','executor_application_id':'generic-batch'}


async def event(a, w, request):
    from .container_execution import authenticate, stage
    body=await request.json(); seq=body.get('seq'); state=body.get('status')
    if not isinstance(seq,int) or seq < 1 or state not in ('RUNNING','UPLOADING','FINALIZING','FAILED'):
        raise __import__('fastapi').HTTPException(422,'通用事件格式无效')
    if seq <= a['last_seq']: return {'accepted':True,'duplicate':True}
    result=None
    if state=='FINALIZING':
        try: result=await asyncio.to_thread(validate_result,a,w,body.get('result'))
        except ValueError as e: raise __import__('fastapi').HTTPException(422,str(e)) from e
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE'); authenticate(a['id'],request); cur=c.execute('SELECT workload,last_seq FROM attempts WHERE id=?',(a['id'],)).fetchone()
        if seq <= cur['last_seq']: return {'accepted':True,'duplicate':True}
        current=db.loads(cur['workload'],{}); current['application_phase']='FINALIZING' if state=='FAILED' else state
        if state=='FAILED': current['failure']=str(body.get('error','通用应用失败'))[:1000]
        c.execute('UPDATE attempts SET workload=?,last_seq=?,updated=?,started=COALESCE(started,?),result=COALESCE(?,result) WHERE id=?',(db.dumps(current),seq,time.time(),time.time(),db.dumps(result) if result else None,a['id']))
        db.event(a['task_id'],'generic_stage',{'stage':'execute','state':state,'message':body.get('error'),'seq':seq},a['id'],c)
    stage(a,'FINALIZING' if state=='FINALIZING' else state); return {'accepted':True}


def complete(a, body):
    w=db.loads(a['workload'],{}); result=validate_result(a,w,body.get('result'),verify_content=True)
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        s=c.execute('SELECT active_attempt FROM segments WHERE id=?',(a['segment_id'],)).fetchone(); t=c.execute('SELECT status FROM tasks WHERE id=?',(a['task_id'],)).fetchone(); cur=c.execute('SELECT status FROM attempts WHERE id=?',(a['id'],)).fetchone()
        if cur[0] in TERMINAL or t[0] in TERMINAL or s[0]!=a['id']: return {'accepted':False}
        now=time.time(); c.execute("UPDATE attempts SET status='SUCCEEDED',finished=?,updated=?,result=?,progress=1 WHERE id=?",(now,now,db.dumps(result),a['id']))
        c.execute('UPDATE segments SET status=\'SUCCEEDED\',result=? WHERE id=?',(db.dumps(result),a['segment_id']))
        c.execute("UPDATE tasks SET status='SUCCEEDED',completed=1,finished=?,updated=?,result=? WHERE id=?",(now,now,db.dumps(result),a['task_id']))
        db.event(a['task_id'],'stage',{'stage':'complete','state':'SUCCEEDED','message':'通用应用成果清单已校验并持久化'},a['id'],c)
    return {'accepted':True}


async def submit(controller, task, segment, aid, payload):
    from .container_execution import save, stage
    a=db.query('SELECT * FROM attempts WHERE id=?',(aid,),one=True); meta=db.loads(task['metadata']); app=meta['application']; params=db.loads(task['params'])
    snapshot=db.loads(db.query('SELECT snapshot FROM nodes WHERE id=?',(a['node_id'],),one=True)['snapshot'])
    base=os.getenv('CHANGAN_CONTAINER_BASE',controller.engine.base)+'/internal/container/'+aid
    image=app['image']
    agent_image=os.getenv('CHANGAN_GENERIC_AGENT_IMAGE') or os.getenv('CHANGAN_VIDEO_IMAGE','')
    if '@sha256:' not in agent_image: raise ValueError('CHANGAN_GENERIC_AGENT_IMAGE 未配置为固定摘要')
    w={**app,'id':'generic','public_id':app['id'],'public_version':app['version'],'job_name':'generic-'+aid.replace('_','-'),
       'cluster':controller.client().cluster,'namespace':controller.client().namespace,'kube_node':snapshot['kube_node'],
       'target_node':a['node_id'],'input_sha256':meta['input']['sha256'],'memory_mb':params['min_memory_mb'],
       'cpu_cores':params['min_cpu_cores'],'gpu_count':params.get('min_gpu_count',0),'created_at':time.time(),
       'agent_image':agent_image,'base_url':base,'output_schema':app['output_schema'],'resource_policy':app['resource_policy']}
    db.execute("UPDATE attempts SET backend='k3s',workload=?,cleanup_state='PENDING' WHERE id=?",(db.dumps(w),aid))
    inputs=[]
    for role,item in meta.get('input_datasets',{}).items():
        inputs.append({'role':role,'url':base+'/inputs/'+role,'filename':item['name']+'.zip','bytes':item['bytes'],'sha256':item['sha256']})
    payload.update({'base_url':base,'inputs':inputs,'application':app,'command':app['command'],'args':app.get('args',[]),'output_schema':app['output_schema'],'input_sha256':meta['input']['sha256']})
    from .kube import generic_job_manifest
    job=await controller.client().submit(generic_job_manifest(a,w,params),payload)
    w=db.loads(db.query('SELECT workload FROM attempts WHERE id=?',(aid,),one=True)['workload']);w['job_uid']=job.metadata.uid;save(a,w);stage(a,'SUBMITTED','通用应用 K3s Job 已提交')
    db.event(a['task_id'],'job_submitted',{'stage':'execute','state':'SUBMITTED','job_name':w['job_name'],'job_uid':w['job_uid'],'image':w['image'],'agent_image':w['agent_image']},aid)
