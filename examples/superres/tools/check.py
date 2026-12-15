from pathlib import Path
import json
import ssl
import httpx
import sys

root = Path.home()/'code/changanPlatform'
kit = Path(__file__).resolve().parents[1]
app = json.loads((kit/'02_register/photo-sr-x3.json').read_text())
with httpx.Client(base_url='http://127.0.0.1:8310', trust_env=False, timeout=10) as c:
    print('管理端', c.get('/health').raise_for_status().json()['status'])
    current = [a for a in c.get('/api/generic-applications').raise_for_status().json()
               if (a['id'],a['version']) == (app['id'],app['version'])]
    print(app['id'],current[0]['status']+'，请勿重复登记' if current else '尚未登记')
    if current and current[0]['image'] != app['image']:
        raise SystemExit('同名版本指向其他镜像，停止并检查登记配置。')
    nodes = [n['id'] for n in c.get('/api/nodes').raise_for_status().json()
             if n['online'] and n['enabled'] and n['snapshot'].get('healthy')]
    print('在线且启用的节点（最终以候选列表为准）：',nodes)
    if not nodes:
        raise SystemExit('无在线节点，请先检查 Thor。')
    schema=c.get('/openapi.json').raise_for_status().json()
    if not any(x['name']=='generic' for x in schema['paths']['/api/datasets']['post'].get('parameters',[])):
        raise SystemExit('平台版本过旧，未支持单图 ZIP。')
with httpx.Client(base_url='https://192.168.50.104:5500',trust_env=False,
                  verify=ssl.create_default_context(cafile=str(root/'certs/registry.crt'))) as c:
    c.get('/v2/').raise_for_status()
    r=c.head('/v2/changan/photo-sr-x3/manifests/1.0.0',headers={'Accept':'application/vnd.oci.image.manifest.v1+json'})
    if r.status_code==404:
        if '--published' in sys.argv:
            raise SystemExit('镜像尚未发布')
        print('镜像仓库正常，待发布')
    else:
        r.raise_for_status()
        if r.headers.get('Docker-Content-Digest') != app['image'].split('@')[1]:
            raise SystemExit('同名标签已指向其他版本，停止，不要覆盖。')
        print('仓库 TLS 正常，镜像摘要与登记 JSON 一致')
