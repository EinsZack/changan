from time import time
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from app import db, main
from app.session_execution import patch_workload
from test_container_execution import pod
from test_session_execution import setup_session


@pytest.mark.asyncio
async def test_workload_near_live_reconciliation_retains_verified_image_after_cleanup(monkeypatch):
    monkeypatch.setattr(main, 'API_KEY', '')
    engine, sessions, task_id = setup_session()
    kube = sessions.owner.kube
    client = TestClient(main.app)
    url = '/api/v1/workloads'

    db.execute("UPDATE attempts SET status='RUNNING' WHERE id='a1'")
    kube.pod_values[0].status.container_statuses = [
        NS(name='video', image_id='registry/image@sha256:observed', container_id='containerd://verified',
           state=NS(waiting=None, terminated=None, running=None))
    ]
    try:
        await sessions.reconcile()
        listing = client.get(url, params={'task_id': task_id}).json()
        assert listing['total'] == 1
        item = listing['items'][0]
        assert item['state'] == 'running'
        assert client.get(url, params={'state': 'running'}).json()['total'] == 1
        assert client.get(url, params={'state': 'idle'}).json()['total'] == 0
        assert item['node_id'] == 'lab-1'
        assert item['segment_number'] == 1
        assert item['pods'][0]['image_id'] == 'registry/image@sha256:observed'
        assert item['pod_snapshot'] == 'current'
        assert 'session-token' not in str(item)

        patch_workload(item['id'], {'last_api_error': time() + 1})
        stale = client.get(f"{url}/{item['id']}").json()
        assert stale['state'] == 'unknown'
        assert stale['pod_snapshot'] == 'last'

        engine.fail_task(task_id, 'cancel', 'CANCELED')
        kube.pod_values = [pod('Succeeded')]
        await sessions.reconcile()
        kube.job_value = None
        kube.pod_values = []
        await sessions.reconcile()

        assert client.get(url, params={'task_id': task_id}).json()['total'] == 0
        history = client.get(url, params={'view': 'history', 'q': 'VIDEO-SESSION-ONE'}).json()
        assert history['total'] == 1
        item = history['items'][0]
        assert item['state'] == 'reclaimed'
        assert item['pod_snapshot'] == 'last'
        assert item['pods'][0]['image_id'] == 'registry/image@sha256:observed'
        assert item['pods'][0]['container_id'] == 'containerd://verified'
        assert item['finished_at']
        assert client.get(f"{url}/{item['id']}").json()['id'] == item['id']
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_inventory_paginates_standalone_jobs_and_excludes_unmaterialized_and_process_tasks(monkeypatch):
    monkeypatch.setattr(main, 'API_KEY', '')
    engine, sessions, task_id = setup_session()
    client = TestClient(main.app)
    now = time()
    attempts = [
        ('a2', 'k3s', {'execution_mode': 'batch_job', 'job_name': 'map-a2', 'image': 'registry/mapping:v1'}),
        ('a3', 'k3s', {'execution_mode': 'task_session'}),
        ('a4', 'process', {'job_name': 'old-process'}),
        ('a5', 'k3s', {'execution_mode': 'batch_job'}),
    ]
    try:
        for aid, backend, workload in attempts:
            db.execute(
                """INSERT INTO attempts
                   (id,task_id,segment_id,node_id,token,status,created,updated,decision,backend,workload,cleanup_state)
                   VALUES(?,?, 's2','another-node','fixture-token','DISPATCHING',?,?, '{}',?,?,'PENDING')""",
                (aid, task_id, now, now, backend, db.dumps(workload)),
            )
        url = '/api/v1/workloads'
        assert client.get(url, params={'view': 'active', 'page_size': 1}).json()['total'] == 2
        items = client.get(url, params={'node_id': 'another-node'}).json()['items']
        assert [(item['id'], item['kind'], item['image']) for item in items] == [
            ('a2', 'job', 'registry/mapping:v1')
        ]
        assert items[0]['state'] == 'submitting'
        assert client.get(url, params={'q': 'missing'}).json()['total'] == 0
        assert client.get(url + '/no-such-workload').status_code == 404
    finally:
        await engine.close()
