"""Platform sidecar for the generic batch protocol.

It is included in the approved generic-agent image. It does not execute user code;
it only downloads declared inputs, verifies outputs and reports an immutable manifest.
"""
import argparse, hashlib, json, os, time, urllib.request, urllib.error
from pathlib import Path

P=Path('/run/task/payload.json'); WORK=Path('/work'); INPUT=WORK/'input'; OUTPUT=WORK/'output'

def payload(): return json.loads(P.read_text())
def headers(p): return {'X-Attempt-Token':p['token'],'X-Pod-UID':os.environ.get('POD_UID','')}
def call(p, path, method='GET', body=None, extra=None, timeout=30):
    h=headers(p); h.update(extra or {})
    data=None if body is None else json.dumps(body,ensure_ascii=False).encode()
    if data: h['Content-Type']='application/json'
    req=urllib.request.Request(p['base_url']+path,data=data,headers=h,method=method)
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read() or b'{}')
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def event(p,state,**extra):
    d={'status':state,'seq':int(time.time_ns()%1000000000),**extra}
    # The coordinator accepts monotonic seq; local counter is persisted in the process.
    d['seq']=event.seq+1;event.seq=d['seq'];return call(p,'/events','POST',d,timeout=30)
event.seq=0

def prepare(p):
    call(p,'/claim','POST',{})
    INPUT.mkdir(parents=True,exist_ok=True); (WORK/'output').mkdir(parents=True,exist_ok=True)
    for item in p.get('inputs',[]):
        role=item['role']; dest=INPUT/role; tmp=dest.with_suffix('.partial'); h=hashlib.sha256(); size=0
        req=urllib.request.Request(p['base_url']+'/inputs/'+role,headers=headers(p))
        with urllib.request.urlopen(req,timeout=180) as r, tmp.open('wb') as f:
            for block in iter(lambda:r.read(1024*1024),b''):
                size+=len(block); h.update(block); f.write(block)
        if size!=item['bytes'] or h.hexdigest()!=item['sha256']: raise RuntimeError('输入 '+role+' 摘要不一致')
        tmp.replace(dest)
    (WORK/'input.json').write_text(json.dumps({'inputs':p.get('inputs',[]),'parameters':p.get('parameters',{}),'application':p.get('application',{})},ensure_ascii=False))

def manifest(p):
    path=OUTPUT/'manifest.json'
    for _ in range(2*max(1,int(p.get('attempt_timeout',3600)))):
        if path.exists(): break
        time.sleep(1)
    if not path.exists(): raise RuntimeError('应用未生成 /work/output/manifest.json')
    raw=json.loads(path.read_text()); items=raw.get('files') if isinstance(raw,dict) else raw
    if not isinstance(items,list): raise RuntimeError('manifest.json 必须包含files数组')
    allowed=p.get('output_schema',{}).get('files',{}); required=set(p.get('output_schema',{}).get('required',allowed)); seen=set(); result=[]; total=0
    for item in items:
        name=item.get('name'); f=OUTPUT/name if isinstance(name,str) else None
        if name not in allowed or name in seen or not f or not f.is_file(): raise RuntimeError('成果清单包含未登记或缺失文件')
        size=f.stat().st_size; sha=digest(f)
        if int(item.get('bytes',size))!=size or item.get('sha256',sha)!=sha: raise RuntimeError('成果 '+name+' 摘要不一致')
        seen.add(name); total+=size; result.append({'name':name,'bytes':size,'sha256':sha})
    if not required <= seen: raise RuntimeError('必要成果未全部生成')
    if total>int(p.get('resource_policy',{}).get('max_output_bytes',16*1024**3)): raise RuntimeError('成果总大小超过配额')
    return result

def run(mode):
    p=payload(); prepare(p)
    if mode=='prepare': return
    try:
        event(p,'RUNNING',progress=0.05)
        items=manifest(p); event(p,'UPLOADING',progress=0.8)
        for item in items:
            f=OUTPUT/item['name']; data=f.read_bytes(); h=item['sha256']
            req=urllib.request.Request(p['base_url']+'/artifacts/'+item['name'],data=data,headers={**headers(p),'X-Content-SHA256':h,'Content-Type':'application/octet-stream'},method='PUT')
            with urllib.request.urlopen(req,timeout=300) as r:r.read()
        event(p,'FINALIZING',progress=1.0,result={'application_id':p['application']['id'],'application_version':p['application']['version'],
            'attempt_id':p['attempt_id'],'task_id':p['task_id'],'segment_id':p['segment_id'],'actual_node':p['target_node'],
            'pod_uid':os.environ.get('POD_UID',''),'artifacts':items,'metrics':json.loads((OUTPUT/'result.json').read_text()) if (OUTPUT/'result.json').exists() else {}})
    except Exception as exc:
        try:event(p,'FAILED',error=str(exc)[:1000])
        finally:raise
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--prepare',action='store_true');ap.add_argument('--watch',action='store_true');a=ap.parse_args();run('prepare' if a.prepare else 'watch')
