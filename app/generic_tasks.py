"""Approved batch applications. Clients select an ID/version, never an image or command."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from . import db, mapping
from .schemas import GenericResourceInput, GenericTaskInput

ID = 'generic-aerial-mapping'
VERSION = '1.0.0'


class Photos(BaseModel):
    model_config = ConfigDict(extra='forbid')
    photos: str = Field(title='照片数据集', pattern=r'^dataset_[a-f0-9]{16}$',
                        json_schema_extra={'format': 'dataset', 'formats': ['zip']})


class MappingParameters(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    preset: Literal['preview', 'standard'] = Field(
        default='preview', title='成果预设',
        json_schema_extra={'enum_labels': ['快速：正射预览', '标准：正射图、点云、DSM']})
    resolution_cm: float = Field(default=10, title='正射分辨率（厘米/像素）', ge=2, le=100, allow_inf_nan=False)
    concurrency: int = Field(default=4, title='CPU 并行度', ge=1, le=8)


OUTPUTS = {'orthophoto.tif': 'orthophoto', 'preview.jpg': 'preview', 'report.pdf': 'report',
           'engine.json': 'engine', 'shots.geojson': 'shots', 'dsm.tif': 'dsm', 'cloud.laz': 'point_cloud'}


def manifest():
    try:
        image = mapping.application()['image']
    except ValueError:
        image = None
    config = db.query("SELECT body FROM configs WHERE category='workflow' AND id=?", (mapping.ID,), one=True)
    required = mapping.required('preview')
    resources = GenericResourceInput.model_json_schema()['properties']
    return {
        'id': ID, 'version': VERSION, 'kind': 'generic', 'name': '通用任务 · 航拍建图算法',
        'enabled': bool(image and config and db.loads(config['body']).get('enabled', True)),
        'execution_mode': 'batch_job', 'executor': 'mapping', 'image': image, 'architectures': ['arm64'],
        'input_type': 'dataset', 'input_schema': Photos.model_json_schema(),
        'parameter_schema': MappingParameters.model_json_schema(),
        'resource_policy': {key: resources[key] for key in ('backend', 'min_memory_mb', 'workspace_gb')},
        'output_schema': {'files': OUTPUTS, 'required_roles': [OUTPUTS[k] for k in sorted(required)],
                          'standard_additional_roles': [OUTPUTS[k] for k in sorted(mapping.required('standard') - required)]},
        'description': '已登记的 ODX 建图应用。单节点 CPU 执行，快速模式返回正射图、预览、报告及重建信息。',
    }


def adapt(body: GenericTaskInput) -> mapping.MappingInput:
    if (body.application_id, body.application_version) != (ID, VERSION):
        raise ValueError('未登记的通用应用或版本')
    source = Photos.model_validate(body.inputs).photos
    params = MappingParameters.model_validate(body.parameters)
    if body.attempt_timeout > body.deadline_seconds:
        raise ValueError('单次超时不能超过任务截止时限')
    return mapping.MappingInput(
        workflow_id=mapping.ID, name=body.name, source=source, algorithm=body.scheduler_algorithm,
        execution_mode='single', priority=body.priority, deadline_seconds=body.deadline_seconds,
        attempt_timeout=body.attempt_timeout, max_retries=body.max_retries,
        **params.model_dump(), **body.resources.model_dump(exclude={'backend'}),
    )


def create(engine, body: GenericTaskInput, key=None, trigger='service', strategy=None):
    executable = adapt(body)
    request = body.model_dump(mode='json')
    # Freeze defaults too: rerunning must not pick up a later version's defaults.
    request['parameters'] = executable.model_dump(include=set(MappingParameters.model_fields))
    spec = manifest()
    if not spec['enabled']:
        raise ValueError('通用应用已禁用或镜像未配置')
    return mapping.create(engine, executable, key, trigger, strategy,
                          generic={'request': request, 'output_schema': spec['output_schema']})
