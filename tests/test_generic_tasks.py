import io, zipfile
from fastapi.testclient import TestClient
from app.main import app, engine
from app import db


def archive():
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w') as z:
        for i in range(3): z.writestr(f'images/flight_{i}.JPG',b'\xff\xd8\xff'+bytes([i]))
    return raw.getvalue()


def dataset(client):
    r=client.post('/api/datasets',files={'file':('example.zip',archive())})
    assert r.status_code==200,r.text
    return r.json()['id']


def body(source):
    return {
        'task_type':'generic',
        'application_id':'generic-aerial-mapping',
        'application_version':'1.0.0',
        'name':'通用建图测试',
        'inputs':{'photos':source},
        'parameters':{'preset':'preview','resolution_cm':10,'concurrency':2},
        'resources':{'backend':'cpu','min_memory_mb':16384,'workspace_gb':32},
        'scheduler_algorithm':'resource_aware',
    }


def test_generic_registry_contract(monkeypatch):
    monkeypatch.setattr(engine,'backend','k3s')
    monkeypatch.setenv('CHANGAN_MAPPING_IMAGE','registry/mapping@sha256:'+'1'*64)
    row=next(x for x in TestClient(app).get('/api/applications').json() if x['id']=='generic-aerial-mapping')
    assert row['enabled'] and row['kind']=='generic' and row['version']=='1.0.0'
    assert row['executor']=='mapping' and row['parameter_schema']['properties']['concurrency']['maximum']==8


def test_generic_create_uses_registered_mapping_executor(monkeypatch):
    monkeypatch.setattr(engine,'backend','k3s')
    monkeypatch.setenv('CHANGAN_MAPPING_IMAGE','registry/mapping@sha256:'+'1'*64)
    client=TestClient(app); did=dataset(client)
    r=client.post('/api/tasks',json=body(did),headers={'Idempotency-Key':'generic-1'})
    assert r.status_code==200,r.text
    task=r.json()['task']; assert task['params']['task_type']=='generic'
    assert task['params']['application_id']=='generic-aerial-mapping'
    assert task['params']['workflow_id']=='generic-batch' and task['params']['executor_workflow']=='aerial-mapping-odx'
    assert task['metadata']['application']['public_id']=='generic-aerial-mapping'
    assert task['metadata']['application']['executor']=='mapping'
    assert task['work_units'][0]['kind']=='photo_reconstruction'
    duplicate=client.post('/api/tasks',json=body(did),headers={'Idempotency-Key':'generic-1'})
    assert duplicate.status_code==200 and duplicate.json()['id']==task['id']


def test_generic_contract_rejects_unknown_or_wrong_input(monkeypatch):
    monkeypatch.setattr(engine,'backend','k3s'); monkeypatch.setenv('CHANGAN_MAPPING_IMAGE','registry/mapping@sha256:'+'1'*64)
    client=TestClient(app)
    bad=body('dataset_'+'a'*16);bad['parameters']['unknown']=1
    assert client.post('/api/tasks',json=bad).status_code==422
    bad=body('not-a-dataset')
    assert client.post('/api/tasks',json=bad).status_code==422
    bad=body('dataset_'+'a'*16);bad['resources']['backend']='gpu'
    assert client.post('/api/tasks',json=bad).status_code==422


def test_generic_preview_and_rerun(monkeypatch):
    import time
    monkeypatch.setattr(engine,'backend','k3s')
    monkeypatch.setenv('CHANGAN_MAPPING_IMAGE','registry/mapping@sha256:'+'1'*64)
    client=TestClient(app); did=dataset(client)
    node={'id':'thor2','enabled':1,'observed':time.time(),'snapshot':{'node_id':'thor2','healthy':True,
          'architecture':'arm64','cpu_cores':3,'ephemeral_storage_gb':50,'available_memory_mb':32000,
          'memory_budget_mb':64000,'capacity':1}}
    monkeypatch.setattr(engine,'nodes',lambda:[node])
    payload=body(did)|{'scheduler_algorithm':'round_robin'}
    def preview(req): return client.post('/api/scheduling/candidates',json={'params':req})
    r=preview(payload);assert r.status_code==200,r.text
    result=r.json(); assert result['workflow_id']=='generic-batch' and result['target_node']=='thor2'
    assert result['requirements']['min_cpu_cores']==2 and result['algorithm']['method']=='round_robin'
    assert preview(payload|{'parameters':{'concurrency':4}}).json()['target_node'] is None
    for change in [{'application_version':'9.9.9'},{'application_id':'unknown'},{'parameters':{'concurrency':True}},
                   {'parameters':{'command':'ls'}},{'inputs':{'photos':'dataset_'+'0'*16}},
                   {'resources':{'image':'other'}},{'deadline_seconds':300}]:
        assert preview(payload|change).status_code==422
        assert client.post('/api/tasks',json=payload|change).status_code==422
    original=client.post('/api/tasks',json=payload).json()['task']
    again=client.post('/api/tasks/'+original['id']+'/rerun').json()['id']
    task=db.task_detail(again)
    assert again!=original['id'] and task['name'].endswith('重跑')
    assert task['params']['parameters']==payload['parameters'] and task['params']['algorithm']=='round_robin'
    assert client.get('/api/overview/tasks').json()['items'][0]['params']['task_type']=='generic'
    assert client.get('/api/overview/statistics').json()['by_workflow'][0]['workflow_id']=='generic-batch'


def test_generic_atomic_idempotency(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(engine,'backend','k3s')
    monkeypatch.setenv('CHANGAN_MAPPING_IMAGE','registry/mapping@sha256:'+'1'*64)
    client=TestClient(app); payload=body(dataset(client))|{'parameters':{}}
    def submit(data): return client.post('/api/tasks',json=data,headers={'Idempotency-Key':'concurrent'})
    with ThreadPoolExecutor(max_workers=4) as workers:
        ids={r.json()['id'] for r in workers.map(submit,[payload]*4)}
    assert len(ids)==1 and len(db.query('SELECT id FROM tasks'))==len(db.query('SELECT id FROM segments'))==1
    assert submit(payload|{'name':'different'}).status_code==422
    assert submit({'workflow_id':'aerial-mapping-odx','source':payload['inputs']['photos']}).status_code==422
    assert db.task_detail(ids.pop())['params']['parameters']=={'preset':'preview','resolution_cm':10,'concurrency':4}
