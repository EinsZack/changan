import io, zipfile
from fastapi.testclient import TestClient
from app.main import app, engine

def archive():
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w') as z:
        for i in range(3): z.writestr(f'images/flight_{i}.JPG', b'\xff\xd8\xff'+bytes([i]))
    return raw.getvalue()

def application(status='ENABLED'):
    return {'id':'generic-json-summary','version':'1.0.0','name':'JSON摘要应用','description':'注册契约测试','status':status,
      'image':'registry.example/team/summary@sha256:'+'a'*64,'architecture':'arm64','command':['python3','-u','/opt/app/main.py'],'args':[],
      'input_schema':{'type':'object','properties':{'source':{'type':'string','format':'dataset','title':'输入ZIP'}},'required':['source']},
      'parameter_schema':{'type':'object','properties':{'threshold':{'type':'integer','minimum':0,'maximum':10,'default':1}},'required':[]},
      'resource_policy':{'backend':'cpu','min_cpu_cores':1,'min_memory_mb':512,'workspace_gb':4,'max_output_bytes':1000000},
      'output_schema':{'files':{'result.json':'summary'},'required':['result.json']}}

def test_application_registry_and_schema_driven_task(monkeypatch):
    monkeypatch.setattr(engine,'backend','k3s'); monkeypatch.setattr(engine,'containers',None)
    client=TestClient(app)
    r=client.post('/api/generic-applications',json=application()); assert r.status_code==200,r.text
    assert client.get('/api/generic-applications').json()[0]['executor']=='generic'
    d=client.post('/api/datasets',files={'file':('input.zip',archive())}).json()['id']
    body={'task_type':'generic','application_id':'generic-json-summary','application_version':'1.0.0','name':'摘要任务','inputs':{'source':d},'parameters':{'threshold':2},'resources':{'backend':'cpu','min_memory_mb':512,'workspace_gb':4},'scheduler_algorithm':'resource_aware'}
    preview=client.post('/api/scheduling/candidates',json={'params':body})
    assert preview.status_code==200,preview.text
    assert preview.json()['requirements']['min_cpu_cores']==1
    assert preview.json()['requirements']['algorithm']==body['scheduler_algorithm']
    r=client.post('/api/tasks',json=body); assert r.status_code==200,r.text
    task=r.json()['task']; assert task['params']['executor_workflow']=='generic-batch'; assert task['metadata']['application']['image'].endswith('a'*64)
    assert any(x['id']=='generic-json-summary' and x['enabled'] for x in client.get('/api/applications').json())
    for bad in [body|{'parameters':{'shell':'rm -rf /'}}, body|{'application_version':'9.9.9'}, body|{'inputs':{'unknown':d}}]:
        assert client.post('/api/tasks',json=bad).status_code==422

def test_registry_requires_immutable_image(monkeypatch):
    client=TestClient(app)
    bad=application(); bad['image']='registry.example/team/summary:latest'
    assert client.post('/api/generic-applications',json=bad).status_code==422
