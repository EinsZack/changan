"""Read-only inventory of the platform's K3s task workloads."""
from time import time
from typing import Literal

from . import db
from .pool_bridge import iso

OBSERVATION_INTERVAL = 5
STALE_AFTER_SECONDS = 30
WorkloadState = Literal[
    'submitting', 'pending', 'image_preparing', 'image_error', 'starting', 'assigned',
    'running', 'idle', 'failed', 'reclaiming', 'reclaimed', 'unknown',
]

# A session is a workload in its own right. Its attempts are assignments to the
# same container. Other K3s attempts materialize as separate Jobs.
WORKLOAD_ROWS = """
    SELECT es.id, 'session' AS kind, es.task_id, t.name AS task_name, t.status AS task_status,
           es.node_id, a.actual_node, es.status, es.cleanup_state, es.workload, es.error,
           es.created, es.updated, es.finished, es.heartbeat_at, es.active_attempt AS attempt_id,
           a.status AS attempt_status, s.id AS segment_id, s.ordinal, s.kind AS segment_kind,
           es.completed, es.model_load_count,
           (SELECT origin.decision FROM attempts origin
            WHERE origin.session_id=es.id ORDER BY origin.created,origin.id LIMIT 1) AS decision
    FROM execution_sessions es
    JOIN tasks t ON t.id=es.task_id
    LEFT JOIN attempts a ON a.id=es.active_attempt
    LEFT JOIN segments s ON s.id=a.segment_id
    UNION ALL
    SELECT a.id, 'job', a.task_id, t.name, t.status,
           a.node_id, a.actual_node, a.status, a.cleanup_state, a.workload, a.error,
           a.created, a.updated, a.finished, NULL, a.id,
           a.status, s.id, s.ordinal, s.kind,
           CASE WHEN a.status='SUCCEEDED' THEN 1 ELSE 0 END, NULL, a.decision
    FROM attempts a
    JOIN tasks t ON t.id=a.task_id
    JOIN segments s ON s.id=a.segment_id
    WHERE a.backend='k3s' AND a.session_id IS NULL
      AND COALESCE(json_extract(a.workload,'$.execution_mode'),'attempt_job')!='task_session'
      AND json_extract(a.workload,'$.job_name') IS NOT NULL
"""

def pod_details(pods):
    items = []
    for pod in pods:
        status = pod.status
        containers = status.container_statuses or []
        container = containers[0] if containers else None
        reasons = [
            state.reason for item in containers
            for state in (item.state.waiting, item.state.terminated)
            if state and state.reason
        ]
        started = getattr(status, 'start_time', None)
        items.append({
            'name': pod.metadata.name, 'uid': pod.metadata.uid, 'node_name': pod.spec.node_name,
            'phase': status.phase, 'reasons': reasons, 'image_id': getattr(container, 'image_id', None),
            'container_id': getattr(container, 'container_id', None),
            'container_name': getattr(container, 'name', None),
            'started_at': started.timestamp() if started else None,
        })
    return items


def observe_pods(workload, details, job_present, observed_at):
    previous = {pod['uid']: pod for pod in (workload.get('last_pods') or workload.get('pods') or [])}
    # A current snapshot may temporarily omit the runtime identity. Only reuse
    # evidence from the same Pod UID, never from a replacement Pod.
    for pod in details:
        prior = previous.get(pod['uid'], {})
        for field in ('image_id', 'container_id', 'container_name', 'started_at'):
            if pod.get(field) is None and prior.get(field) is not None:
                pod[field] = prior[field]
    changed = workload.get('pods') != details
    if not changed and workload.get('job_present') == job_present and (
        observed_at - (workload.get('pod_observed_at') or 0) < OBSERVATION_INTERVAL
    ):
        return {}
    patch = {'pods': details, 'job_present': job_present, 'pod_observed_at': observed_at}
    if details:
        patch.update(last_pods=details, pod_seen_at=observed_at)
    elif workload.get('pods') and not workload.get('last_pods'):
        patch.update(last_pods=workload['pods'], pod_seen_at=workload.get('pod_observed_at'))
    return patch


def _state(row, workload, pods, now):
    if row['cleanup_state'] == 'DONE':
        return 'reclaimed'
    observed = workload.get('pod_observed_at')
    if (observed is not None and now - observed > STALE_AFTER_SECONDS) or (
        workload.get('last_api_error', 0) > (observed or 0)
    ):
        return 'unknown'
    if row['status'] in ('STOPPING', 'CLEANING') or workload.get('cleanup_requested'):
        return 'reclaiming'
    if row['status'] in ('UNKNOWN', 'LOST'):
        return 'unknown'
    if any(reason in ('ErrImagePull', 'ImagePullBackOff', 'InvalidImageName', 'ImageInspectError')
           for pod in pods for reason in (pod.get('reasons') or [])):
        return 'image_error'
    if row['status'] in ('FAILED', 'CANCELED', 'TIMED_OUT') or any(pod.get('phase') == 'Failed' for pod in pods):
        return 'failed'
    if row['attempt_status'] in ('RUNNING', 'UPLOADING', 'FINALIZING'):
        return 'running'
    if row['status'] == 'READY':
        return 'assigned' if row['attempt_id'] else 'idle'
    if row['status'] == 'PULLING' or any(
        item.get('image_started_at') and not item.get('image_ready_at')
        and not item.get('container_started_at')
        for pod in pods if pod.get('phase') == 'Pending'
        if (item := (workload.get('lifecycle') or {}).get(pod.get('uid'), {}))
    ):
        return 'image_preparing'
    if pods or workload.get('pod_uid'):
        return 'starting'
    return 'pending' if workload.get('job_uid') else 'submitting'


def _row(row, bindings, now):
    workload = db.loads(row['workload'], {})
    binding = bindings.get(row['node_id'], {})
    decision = db.loads(row['decision'], {})
    pool = next((candidate.get('pool') or {} for candidate in decision.get('candidates') or []
                 if candidate.get('node_id') == row['node_id']), {})
    reported_pods = workload.get('pods') or []
    history = row['cleanup_state'] == 'DONE'
    pods = reported_pods or workload.get('last_pods') or []
    state = _state(row, workload, reported_pods, now)
    actual = next((pod.get('node_name') for pod in pods if pod.get('node_name')), None)
    fields = {key: row[key] for key in (
        'id', 'kind', 'task_id', 'task_name', 'task_status', 'node_id', 'actual_node',
        'status', 'attempt_status', 'attempt_id', 'segment_id', 'segment_kind',
        'cleanup_state', 'completed', 'model_load_count', 'error',
    )}
    return fields | {
        'state': state,
        'node_name': binding.get('node_name') or row['node_id'],
        'physical_node_id': pool.get('pool_node_id') or binding.get('pool_node_id'),
        'pool_cluster_id': pool.get('cluster_id'),
        'k3s_cluster': workload.get('cluster'), 'namespace': workload.get('namespace'),
        'job_name': workload.get('job_name'), 'job_uid': workload.get('job_uid'),
        'pod_name': workload.get('pod_name') or (pods[0].get('name') if pods else None),
        'pod_uid': workload.get('pod_uid') or (pods[0].get('uid') if pods else None),
        'target_kube_node': workload.get('kube_node'),
        'actual_kube_node': workload.get('node_name') or actual,
        'image': workload.get('image'), 'memory_mb': workload.get('memory_mb'),
        'gpu_access': workload.get('gpu_access'), 'cpu_cores': workload.get('cpu_cores'),
        'segment_number': row['ordinal'] + 1 if row['ordinal'] is not None else None,
        'pods': pods, 'pod_snapshot': 'current' if reported_pods and not history and state != 'unknown' else 'last',
        'observed_at': iso(workload.get('pod_observed_at')),
        'last_pod_at': iso(workload.get('pod_seen_at')),
        'created_at': iso(row['created']), 'updated_at': iso(row['updated']),
        'finished_at': iso(row['finished']), 'heartbeat_at': iso(row['heartbeat_at']),
    }


def list_workloads(bindings, *, view, node_id, task_id, keyword, state, page, page_size):
    now = time()
    filters = []
    args = []
    if view != 'all':
        filters.append("cleanup_state = 'DONE'" if view == 'history' else "cleanup_state != 'DONE'")
    if node_id:
        filters.append('node_id = ?')
        args.append(node_id)
    if task_id:
        filters.append('task_id = ?')
        args.append(task_id)
    if state:
        filters.append('workload_state(status, cleanup_state, attempt_status, attempt_id, workload) = ?')
        args.append(state)
    if keyword:
        filters.append("""instr(lower(task_name || ' ' || task_id || ' ' || node_id || ' ' ||
          COALESCE(json_extract(workload,'$.job_name'),'') || ' ' ||
          COALESCE(json_extract(workload,'$.pod_name'),'') || ' ' ||
          COALESCE(json_extract(workload,'$.pods[0].name'),json_extract(workload,'$.last_pods[0].name'),'') || ' ' ||
          COALESCE(json_extract(workload,'$.image'),'')), lower(?)) > 0""")
        args.append(keyword.strip())
    where = ' WHERE ' + ' AND '.join(filters) if filters else ''
    cte = 'WITH workloads AS (' + WORKLOAD_ROWS + ') '
    def matches_state(status, cleanup_state, attempt_status, attempt_id, raw_workload):
        row = {'status': status, 'cleanup_state': cleanup_state,
               'attempt_status': attempt_status, 'attempt_id': attempt_id}
        workload = db.loads(raw_workload, {})
        return _state(row, workload, workload.get('pods') or [], now)

    with db.connect() as connection:
        if state:
            connection.create_function('workload_state', 5, matches_state)
        connection.execute('BEGIN')
        total = connection.execute(cte + 'SELECT count(*) FROM workloads' + where, args).fetchone()[0]
        page = min(page, max(1, (total + page_size - 1) // page_size))
        rows = connection.execute(
            cte + 'SELECT * FROM workloads' + where + ' ORDER BY created DESC,id DESC LIMIT ? OFFSET ?',
            (*args, page_size, (page - 1) * page_size),
        ).fetchall()
        known = connection.execute(cte + 'SELECT DISTINCT node_id FROM workloads').fetchall()
    node_ids = sorted(set(bindings) | {row['node_id'] for row in known})
    return {
        'items': [_row(row, bindings, now) for row in rows], 'total': total, 'page': page,
        'page_size': page_size, 'updated_at': iso(now),
        'nodes': [{'id': id, 'name': bindings.get(id, {}).get('node_name') or id} for id in node_ids],
    }


def get_workload(workload_id, bindings):
    row = db.query('SELECT * FROM (' + WORKLOAD_ROWS + ') WHERE id = ?', (workload_id,), one=True)
    return _row(row, bindings, time()) if row else None
