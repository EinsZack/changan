"""Persistent registry and contract validation for approved generic applications.

The registry is declarative: submitters select an approved id/version; they never
submit an image or shell command. Registration requires an immutable OCI digest and
explicit input/parameter/resource/output contracts.
"""
from __future__ import annotations
import re, time
from typing import Any
from . import db

ID_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{1,63}$')
VER_RE = re.compile(r'^\d+\.\d+\.\d+$')
IMAGE_RE = re.compile(r'^[^@\s]+@sha256:[0-9a-f]{64}$')
FORMATS = {'dataset', 'file', 'text', 'json', 'number', 'boolean'}
ARCHES = {'amd64', 'arm64'}
STATUSES = {'DRAFT', 'ENABLED', 'DISABLED'}


def _obj(value, name):
    if not isinstance(value, dict) or value.get('type') != 'object':
        raise ValueError(f'{name} 必须是 type=object 的JSON Schema')
    props = value.get('properties', {})
    if not isinstance(props, dict) or len(props) > 32:
        raise ValueError(f'{name}.properties 必须是最多32项的对象')
    required = value.get('required', [])
    if not isinstance(required, list) or not all(isinstance(x, str) and x in props for x in required):
        raise ValueError(f'{name}.required 必须引用已声明字段')
    for key, spec in props.items():
        if not ID_RE.fullmatch(key.replace('.', '_')):
            raise ValueError(f'{name} 字段名无效: {key}')
        if not isinstance(spec, dict) or spec.get('type') not in {'string','number','integer','boolean'}:
            raise ValueError(f'{name}.{key} 只支持 string/number/integer/boolean')
        fmt = spec.get('format')
        if fmt and fmt not in FORMATS:
            raise ValueError(f'{name}.{key}.format 不支持: {fmt}')
        if spec.get('enum') is not None and (not isinstance(spec['enum'], list) or len(spec['enum']) > 32):
            raise ValueError(f'{name}.{key}.enum 无效')
    return value


def normalize(spec: dict[str, Any], *, allow_draft=True) -> dict[str, Any]:
    if not isinstance(spec, dict): raise ValueError('应用登记内容必须是JSON对象')
    app_id = str(spec.get('id', '')).strip(); version = str(spec.get('version', '')).strip()
    if not ID_RE.fullmatch(app_id): raise ValueError('应用ID必须为小写字母、数字、下划线或短横线，长度2～64')
    if not VER_RE.fullmatch(version): raise ValueError('版本必须使用语义版本号，例如1.0.0')
    image = str(spec.get('image', '')).strip()
    if not IMAGE_RE.fullmatch(image): raise ValueError('镜像必须使用不可变摘要，例如registry/app@sha256:<64位摘要>')
    name = str(spec.get('name', '')).strip()
    if not name or len(name) > 120: raise ValueError('应用名称不能为空且不能超过120字')
    arch = spec.get('architecture', 'arm64')
    if arch not in ARCHES: raise ValueError('architecture 仅支持 amd64 或 arm64')
    status = spec.get('status', 'DRAFT')
    if status not in STATUSES or (status == 'DRAFT' and not allow_draft): raise ValueError('应用状态无效')
    command = spec.get('command')
    args = spec.get('args', [])
    if not isinstance(command, list) or not command or len(command) > 16 or not all(isinstance(x, str) and x and len(x) <= 512 for x in command):
        raise ValueError('command 必须是非空字符串数组，不支持shell字符串')
    if not isinstance(args, list) or len(args) > 64 or not all(isinstance(x, str) and len(x) <= 2048 for x in args):
        raise ValueError('args 必须是字符串数组')
    input_schema = _obj(spec.get('input_schema'), 'input_schema')
    parameter_schema = _obj(spec.get('parameter_schema', {'type':'object','properties':{},'required':[]}), 'parameter_schema')
    formats = {v.get('format') for v in input_schema.get('properties', {}).values() if v.get('format')}
    if not formats or not formats <= FORMATS: raise ValueError('input_schema 至少声明一个带format的输入字段')
    output = spec.get('output_schema')
    if not isinstance(output, dict): raise ValueError('output_schema 必须是对象')
    files = output.get('files')
    if not isinstance(files, dict) or not files or len(files) > 32:
        raise ValueError('output_schema.files 必须是非空的 文件名->成果角色 对象')
    for filename, role in files.items():
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', str(filename)) or '/' in filename or '\\' in filename:
            raise ValueError(f'成果文件名无效: {filename}')
        if not isinstance(role, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{1,63}', role): raise ValueError(f'成果角色无效: {role}')
    required = output.get('required', list(files))
    if not isinstance(required, list) or not required or not set(required) <= set(files): raise ValueError('output_schema.required 必须引用files中的文件')
    policy = spec.get('resource_policy', {})
    if not isinstance(policy, dict): raise ValueError('resource_policy 必须是对象')
    backend = policy.get('backend', 'cpu')
    if backend not in {'cpu', 'gpu'}: raise ValueError('resource_policy.backend 仅支持 cpu/gpu')
    policy = {'backend':backend, 'min_cpu_cores':int(policy.get('min_cpu_cores', 1)),
              'min_gpu_count':int(policy.get('min_gpu_count', 1 if backend == 'gpu' else 0)),
              'min_memory_mb':int(policy.get('min_memory_mb', 4096)),
              'workspace_gb':int(policy.get('workspace_gb', 16)),
              'max_output_bytes':int(policy.get('max_output_bytes', 4*1024**3))}
    if not 1 <= policy['min_cpu_cores'] <= 128 or not 0 <= policy['min_gpu_count'] <= 8:
        raise ValueError('CPU/GPU资源需求超出允许范围')
    if not 256 <= policy['min_memory_mb'] <= 49152 or not 1 <= policy['workspace_gb'] <= 512:
        raise ValueError('内存或工作空间需求超出允许范围')
    if not 1 <= policy['max_output_bytes'] <= 16*1024**3: raise ValueError('成果总大小必须在1B～16GiB')
    normalized = {'id':app_id,'version':version,'name':name,'description':str(spec.get('description','')).strip()[:500],
        'status':status,'image':image,'architecture':arch,'command':command,'args':args,
        'input_schema':input_schema,'parameter_schema':parameter_schema,'resource_policy':policy,
        'output_schema':{'files':files,'required':required,'protocol_version':1},
        'executor':'generic','execution_mode':'batch_job'}
    return normalized


def _row(row):
    if not row: return None
    body = db.loads(row['body'], {})
    body['created'] = row['created']; body['updated'] = row['updated']
    return body


def list_applications(include_disabled=True):
    sql = 'SELECT * FROM generic_applications'
    if not include_disabled: sql += " WHERE status='ENABLED'"
    return [_row(r) for r in db.query(sql + ' ORDER BY id, version')]


def get(app_id, version=None):
    row = db.query('SELECT * FROM generic_applications WHERE id=? AND version=?' if version else "SELECT * FROM generic_applications WHERE id=? ORDER BY version DESC LIMIT 1", (app_id, version) if version else (app_id,), one=True)
    return _row(row)


def save(spec):
    body = normalize(spec)
    now = time.time()
    with db.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('''INSERT INTO generic_applications(id,version,name,status,body,created,updated)
                     VALUES(?,?,?,?,?,?,?) ON CONFLICT(id,version) DO UPDATE SET name=excluded.name,status=excluded.status,body=excluded.body,updated=excluded.updated''',
                  (body['id'], body['version'], body['name'], body['status'], db.dumps(body), now, now))
    return get(body['id'], body['version'])


def delete(app_id, version):
    return bool(db.execute('DELETE FROM generic_applications WHERE id=? AND version=?', (app_id, version)))
