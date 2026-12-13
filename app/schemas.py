from pydantic import BaseModel, Field, ConfigDict
from typing import Literal, Any
from .mapping import MappingInput
class GenericResourceInput(BaseModel):
    model_config=ConfigDict(extra='forbid', strict=True)
    backend: Literal['cpu','gpu']='cpu'
    min_memory_mb: int=Field(title="内存预算（MiB）",default=16384,ge=256,le=49152)
    workspace_gb: int=Field(title="工作空间（GiB）",default=32,ge=1,le=512)
    node_ids: list[str]=Field(default_factory=list,max_length=64)
    required_tags: list[str]=Field(default_factory=list,max_length=20)
    pool_cluster_id: str|None=Field(default=None,max_length=100)
    pool_labels: list[str]=Field(default_factory=list,max_length=20)

class GenericTaskInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    task_type: Literal['generic']
    application_id: str=Field(pattern=r'^[a-z0-9][a-z0-9_-]{1,63}$')
    application_version: str=Field(pattern=r'^\d+\.\d+\.\d+$')
    name: str=Field(default='通用任务',max_length=120,min_length=1)
    inputs: dict[str,str]=Field(min_length=1,max_length=8)
    parameters: dict[str,Any]=Field(default_factory=dict)
    resources: GenericResourceInput=Field(default_factory=GenericResourceInput)
    scheduler_algorithm: Literal['resource_aware','round_robin']='resource_aware'
    priority: int=Field(default=0,ge=0,le=10)
    deadline_seconds: int=Field(default=14400,ge=300,le=86400)
    attempt_timeout: int=Field(default=10800,ge=300,le=86400)
    max_retries: int=Field(default=0,ge=0,le=2)

class TaskInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name: str=Field(default='协同视频分析',max_length=120,min_length=1)
    source: str='demo'
    algorithm: str='resource_aware'
    segment_seconds: float=Field(default=4,ge=1,le=120)
    sample_fps: float=Field(default=2,ge=0.2,le=15)
    confidence: float=Field(default=0.35,ge=0.05,le=0.95)
    priority: int=Field(default=0,ge=0,le=10)
    deadline_seconds: int=Field(default=600,ge=10,le=86400)
    attempt_timeout: int=Field(default=300,ge=5,le=3600)
    max_retries: int=Field(default=2,ge=0,le=5)
    min_memory_mb: int=Field(default=256,ge=64)
    node_ids: list[str]=Field(default_factory=list,max_length=64)
    required_tags: list[str]=Field(default_factory=list,max_length=20)
    architecture: str|None=None
    location: str|None=Field(default=None,max_length=100)
    workflow_id: str='video-analysis'
    # Resource-pool requirements (stage-1 admission by the pool management plane).
    pool_cluster_id: str|None=Field(default=None,max_length=100)
    pool_labels: list[str]=Field(default_factory=list,max_length=20)
    min_cpu_cores: int|None=Field(default=None,ge=1,le=1024)
    min_gpu_count: int|None=Field(default=None,ge=0,le=64)
class NodeInput(BaseModel):
    id: str=Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    endpoint: str
    cluster_id: str='external'
    kind: Literal['server_process','vehicle','simulated']='server_process'
class StrategyInput(BaseModel):
    name: str=Field(min_length=1,max_length=120)
    kind: Literal['service','periodic']='periodic'
    interval_seconds: int=Field(default=300,ge=15,le=86400)
    enabled: bool=True
    # Periodic strategies are limited to the original templates.
    params: MappingInput|TaskInput=Field(default_factory=TaskInput)

class CandidateInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    # Same body as the task-creation form, so the preview checks exactly what will be submitted.
    params: MappingInput|TaskInput|GenericTaskInput=Field(default_factory=TaskInput)
    duration_seconds: float=Field(default=4,gt=0,le=600)
    input_bytes: int=Field(default=0,ge=0,le=8*1024**3)  # photo bundles may reach the 2 GiB upload cap


def template_params(data: dict) -> 'MappingInput|TaskInput|GenericTaskInput':
    """Parse stored task/strategy parameters into the template's own input model."""
    if data.get('task_type')=='generic': return GenericTaskInput(**data)
    return MappingInput(**data) if data.get('workflow_id')=='aerial-mapping-odx' else TaskInput(**data)
