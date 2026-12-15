"""Generic application registry, contract validation and task creation.

The aerial mapping application remains a compatibility adapter. Other approved
applications use the generic batch-job protocol and a registry snapshot frozen into
each task before dispatch.
"""
from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, ConfigDict, Field
from . import db, mapping
from .schemas import GenericResourceInput, GenericTaskInput
from .generic_registry import get as get_registered

ID = 'generic-aerial-mapping'
VERSION = '1.0.0'

class Photos(BaseModel):
    model_config = ConfigDict(extra='forbid')
    photos: str = Field(title='照片数据集', pattern=r'^dataset_[a-f0-9]{16}$',
                        json_schema_extra={'format': 'dataset', 'formats': ['zip']})

class MappingParameters(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    preset: Literal['preview', 'standard'] = Field(default='preview', title='成果预设',
        json_schema_extra={'enum_labels': ['快速：正射预览', '标准：正射图、点云、DSM']})
    resolution_cm: float = Field(default=10, title='正射分辨率（厘米/像素）', ge=2, le=100, allow_inf_nan=False)
    concurrency: int = Field(default=4, title='CPU 并行度', ge=1, le=8)

OUTPUTS = {'orthophoto.tif': 'orthophoto', 'preview.jpg': 'preview', 'report.pdf': 'report',
           'engine.json': 'engine', 'shots.geojson': 'shots', 'dsm.tif': 'dsm', 'cloud.laz': 'point_cloud'}


def manifest():
    try: image = mapping.application()['image']
    except ValueError: image = None
    config = db.query("SELECT body FROM configs WHERE category='workflow' AND id=?", (mapping.ID,), one=True)
    required = mapping.required('preview')
    resources = GenericResourceInput.model_json_schema()['properties']
    return {'id': ID, 'version': VERSION, 'kind': 'generic', 'name': '通用任务 · 航拍建图算法',
        'status': 'ENABLED' if image and config and db.loads(config['body']).get('enabled', True) else 'DISABLED',
        'enabled': bool(image and config and db.loads(config['body']).get('enabled', True)),
        'execution_mode': 'batch_job', 'executor': 'mapping', 'image': image, 'architecture': 'arm64',
        'command': ['python3', '-u', '/opt/changan/mapping_worker.py'], 'input_type': 'dataset',
        'input_schema': Photos.model_json_schema(), 'parameter_schema': MappingParameters.model_json_schema(),
        'resource_policy': {key: resources[key] for key in ('backend', 'min_memory_mb', 'workspace_gb')},
        'output_schema': {'files': OUTPUTS, 'required': [OUTPUTS[k] for k in sorted(required)],
                          'standard_additional_roles': [OUTPUTS[k] for k in sorted(mapping.required('standard') - required)]},
        'description': '已登记的 ODX 建图应用。单节点 CPU 执行，快速模式返回正射图、预览、报告及重建信息。'}


def public_registered(app):
    body = dict(app)
    body.update({'kind': 'generic', 'enabled': app.get('status') == 'ENABLED', 'input_type': 'generic',
                 'executor': 'generic', 'execution_mode': 'batch_job'})
    return body


def _schema_value(spec: dict, value: Any, label: str):
    typ = spec.get('type'); fmt = spec.get('format')
    if typ == 'string' and not isinstance(value, str): raise ValueError(f'{label} 必须是字符串')
    if typ == 'number' and (isinstance(value, bool) or not isinstance(value, (int, float))): raise ValueError(f'{label} 必须是数字')
    if typ == 'integer' and (isinstance(value, bool) or not isinstance(value, int)): raise ValueError(f'{label} 必须是整数')
    if typ == 'boolean' and not isinstance(value, bool): raise ValueError(f'{label} 必须是布尔值')
    if isinstance(value, str) and len(value) > int(spec.get('maxLength', 4096)): raise ValueError(f'{label} 超过长度限制')
    if 'enum' in spec and value not in spec['enum']: raise ValueError(f'{label} 不在允许值范围内')
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 'minimum' in spec and value < spec['minimum']: raise ValueError(f'{label} 小于最小值')
        if 'maximum' in spec and value > spec['maximum']: raise ValueError(f'{label} 大于最大值')
    if fmt == 'dataset':
        if not isinstance(value, str) or not value.startswith('dataset_'): raise ValueError(f'{label} 必须选择已登记数据集')
        if not db.query('SELECT id FROM datasets WHERE id=?', (value,), one=True): raise ValueError(f'{label} 指向的数据集不存在')
    return value


def validate_contract(app: dict, inputs: dict, parameters: dict):
    for section, payload in [('inputs', inputs), ('parameters', parameters)]:
        if not isinstance(payload, dict): raise ValueError(f'{section} 必须是对象')
        schema = app['input_schema'] if section == 'inputs' else app['parameter_schema']
        props = schema.get('properties', {}); required = schema.get('required', [])
        missing = [key for key in required if key not in payload]
        if missing: raise ValueError(f'{section} 缺少必填字段: {", ".join(missing)}')
        unknown = set(payload) - set(props)
        if unknown: raise ValueError(f'{section} 存在未登记字段: {", ".join(sorted(unknown))}')
        for key, value in payload.items(): _schema_value(props[key], value, f'{section}.{key}')
    datasets = {key: value for key, value in inputs.items() if app['input_schema']['properties'][key].get('format') == 'dataset'}
    if not datasets: raise ValueError('通用任务初版至少需要一个format=dataset的输入字段')
    return datasets


def _resource_params(app, body: GenericTaskInput):
    policy = app.get('resource_policy', {})
    resources = body.resources.model_dump()
    params = {'min_memory_mb': resources.get('min_memory_mb') or policy.get('min_memory_mb', 4096),
              'workspace_gb': resources.get('workspace_gb') or policy.get('workspace_gb', 16),
              'min_cpu_cores': policy.get('min_cpu_cores', 1),
              'min_gpu_count': policy.get('min_gpu_count', 0),
              'architecture': app.get('architecture', 'arm64'), 'node_ids': resources.get('node_ids', []),
              'required_tags': resources.get('required_tags', []), 'pool_cluster_id': resources.get('pool_cluster_id'),
              'pool_labels': resources.get('pool_labels', []), 'backend': policy.get('backend', 'cpu')}
    if params['backend'] == 'gpu' and params['min_gpu_count'] < 1: params['min_gpu_count'] = 1
    if resources.get('backend') and resources['backend'] != params['backend']:
        raise ValueError(f"应用要求{params['backend']}后端，不能改为{resources['backend']}")
    if params['min_memory_mb'] < int(policy.get('min_memory_mb', 256)):
        raise ValueError('任务内存预算不能低于应用登记的最小内存')
    if params['workspace_gb'] < int(policy.get('workspace_gb', 1)):
        raise ValueError('任务工作空间不能低于应用登记的最小工作空间')
    return params


def adapt(body: GenericTaskInput) -> mapping.MappingInput:
    if (body.application_id, body.application_version) != (ID, VERSION): raise ValueError('未登记的航拍建图应用或版本')
    source = Photos.model_validate(body.inputs).photos; params = MappingParameters.model_validate(body.parameters)
    if body.attempt_timeout > body.deadline_seconds: raise ValueError('单次超时不能超过任务截止时限')
    return mapping.MappingInput(workflow_id=mapping.ID, name=body.name, source=source, algorithm=body.scheduler_algorithm,
        execution_mode='single', priority=body.priority, deadline_seconds=body.deadline_seconds,
        attempt_timeout=body.attempt_timeout, max_retries=body.max_retries, **params.model_dump(),
        **body.resources.model_dump(exclude={'backend'}))


def registered_plan(body: GenericTaskInput):
    """Resolve the same contract for the candidate preview and for task creation."""
    app = get_registered(body.application_id, body.application_version)
    if not app or app.get('status') != 'ENABLED': raise ValueError('通用应用不存在、未审核或已禁用')
    if body.attempt_timeout > body.deadline_seconds: raise ValueError('单次超时不能超过任务截止时限')
    datasets = validate_contract(app, body.inputs, body.parameters)
    primary_role, source = next(iter(datasets.items()))
    data = db.query('SELECT * FROM datasets WHERE id=?', (source,), one=True)
    params = body.model_dump()
    params.update(_resource_params(app, body), workflow_id='generic-batch', executor_workflow='generic-batch', execution_mode='single')
    params['resources'] = {**body.resources.model_dump(), **_resource_params(app, body)}
    params['algorithm'] = body.scheduler_algorithm
    return app, datasets, primary_role, source, data, params


def _create_generic(engine, body: GenericTaskInput, key=None, trigger='service', strategy=None):
    if engine.backend != 'k3s': raise ValueError('通用应用仅支持K3s batch Job执行')
    app, datasets, primary_role, source, data, params = registered_plan(body)
    metadata = {'execution_backend': engine.backend, 'application': app, 'generic_request': body.model_dump(mode='json'),
                'input': {'role': primary_role, 'id': source, 'path': data['path'], 'bytes': data['bytes'], 'sha256': data['sha256']},
                'input_datasets': {role: {k: row[k] for k in ('id','name','path','bytes','sha256','image_count')} for role, value in datasets.items() for row in [db.query('SELECT * FROM datasets WHERE id=?', (value,), one=True)]},
                'algorithm_snapshot': db.loads(db.query("SELECT body FROM configs WHERE category='algorithm' AND id=?", (body.scheduler_algorithm,), one=True)['body']),
                'output_schema': app['output_schema']}
    tid = db.uid('task'); now = __import__('time').time()
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if key:
            old = c.execute('SELECT id,params FROM tasks WHERE idempotency_key=?', (key,)).fetchone()
            if old:
                if db.loads(old['params']) != params: raise ValueError('幂等键对应参数不一致')
                return old['id']
        c.execute('INSERT INTO tasks(id,name,source,status,created,updated,params,metadata,total,completed,idempotency_key,started,trigger_type,strategy_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (tid, body.name, source, 'RUNNING', now, now, db.dumps(params), db.dumps(metadata), 1, 0, key, now, trigger, strategy))
        c.execute('INSERT INTO segments(id,task_id,ordinal,start,end,path,kind) VALUES(?,?,0,0,0,?,?)', (db.uid('unit'), tid, data['path'], 'generic_batch'))
        db.event(tid, 'created', {'stage':'validate','state':'SUCCEEDED','application_id':body.application_id,'application_version':body.application_version,'input_role':primary_role,'trigger_type':trigger,'strategy_id':strategy}, conn=c)
    return tid


def create(engine, body: GenericTaskInput, key=None, trigger='service', strategy=None):
    if (body.application_id, body.application_version) == (ID, VERSION):
        executable = adapt(body); request = body.model_dump(mode='json'); request['parameters'] = executable.model_dump(include=set(MappingParameters.model_fields)); spec = manifest()
        if not spec['enabled']: raise ValueError('航拍建图应用已禁用或镜像未配置')
        return mapping.create(engine, executable, key, trigger, strategy, generic={'request': request, 'output_schema': spec['output_schema']})
    return _create_generic(engine, body, key, trigger, strategy)
