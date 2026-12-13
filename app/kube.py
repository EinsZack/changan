"""Kubernetes API boundary. Every call is bounded and run off the async event loop."""
import asyncio, os
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
from kubernetes.utils.quantity import parse_quantity
from .pool_bridge import machine_digest

LABEL = 'changan.io/node-id'
APP = 'changan-video'
class Kube:
    def __init__(self):
        cfg=client.Configuration()
        config.load_kube_config(os.environ['CHANGAN_KUBECONFIG'],client_configuration=cfg)
        cfg.retries=0
        self.api=client.ApiClient(cfg)
        self.core=client.CoreV1Api(self.api); self.batch=client.BatchV1Api(self.api)
        self.namespace=os.getenv('CHANGAN_NAMESPACE','changan')
        self.cluster=os.getenv('CHANGAN_CLUSTER_ID','changan-dev')
    async def call(self,fn,*args,**kwargs):
        return await asyncio.to_thread(fn,*args,**kwargs,_request_timeout=(3,8))
    async def nodes(self):
        nodes=await self.call(self.core.list_node,label_selector=LABEL)
        pods=await self.call(self.core.list_namespaced_pod,self.namespace,label_selector='app in (changan-video,changan-mapping,changan-generic)')
        output=[]
        for n in nodes.items:
            labels=n.metadata.labels; ready=any(c.type=='Ready' and c.status=='True' for c in n.status.conditions or [])
            ready=ready and not n.spec.unschedulable and not any(t.effect in ('NoSchedule','NoExecute') for t in n.spec.taints or [])
            active=sum(p.spec.node_name==n.metadata.name and p.status.phase not in ('Succeeded','Failed') for p in pods.items)
            memory=int(parse_quantity(n.status.allocatable.get('memory','0'))/1024**2)
            budget=min(memory,int(labels.get('changan.io/memory-mib',memory)))
            output.append({'id':labels[LABEL],'name':n.metadata.name,'uid':n.metadata.uid,'healthy':ready,
                'architecture':labels.get('kubernetes.io/arch'),'memory':budget,'active':active,
                'ephemeral_storage_gb':float(parse_quantity(n.status.allocatable.get('ephemeral-storage','0')))/1024**3,
                'gpu_slots':int(n.status.allocatable.get('nvidia.com/gpu','0')),'capacity':int(labels.get('changan.io/slots','1')),'kind':labels.get('changan.io/kind','k3s_node'),
                'runtime':n.status.node_info.container_runtime_version,'kubelet':n.status.node_info.kubelet_version,
                'physical_host':labels.get('changan.io/physical-host',n.metadata.name),
                # Only a digest is kept; it is matched against the pool Agent's machine-id digest.
                'machine_id_sha256':machine_digest(getattr(n.status.node_info,'machine_id',None)),
                'cpu_cores':float(parse_quantity(n.status.allocatable.get('cpu','0'))),
                'internal_ip':next((a.address for a in n.status.addresses or [] if a.type=='InternalIP'),None)})
        return output
    async def job(self,name):
        try:return await self.call(self.batch.read_namespaced_job,name,self.namespace)
        except ApiException as e:
            if e.status==404:return None
            raise
    async def pods(self,name):
        return (await self.call(self.core.list_namespaced_pod,self.namespace,label_selector='job-name='+name)).items
    async def pod_events(self,uid):
        return (await self.call(self.core.list_namespaced_event,self.namespace,field_selector='involvedObject.uid='+uid)).items
    async def submit(self,manifest,payload):
        name=manifest['metadata']['name']
        secret={'apiVersion':'v1','kind':'Secret','metadata':{'name':name,'labels':dict(manifest['metadata']['labels'])},'stringData':{'payload.json':__import__('json').dumps(payload)}}
        try: await self.call(self.core.create_namespaced_secret,self.namespace,secret)
        except ApiException as e:
            if e.status!=409:raise
        try: return await self.call(self.batch.create_namespaced_job,self.namespace,manifest)
        except ApiException as e:
            if e.status!=409:raise
            job=await self.job(name)
            identity='session' if 'session_id' in payload else 'attempt'
            if job.metadata.labels.get('changan.io/'+identity)!=payload[identity+'_id']:raise ValueError('Job identity collision')
            return job
    async def logs(self,name):
        return await self.call(self.core.read_namespaced_pod_log,name,self.namespace,tail_lines=50,limit_bytes=8000)
    async def delete(self,name):
        try:await self.call(self.batch.delete_namespaced_job,name,self.namespace,propagation_policy='Foreground')
        except ApiException as e:
            if e.status!=404:raise
    async def delete_secret(self,name):
        try:await self.call(self.core.delete_namespaced_secret,name,self.namespace)
        except ApiException as e:
            if e.status!=404:raise

def job_manifest(a, workload, params):
    name=workload['job_name']
    return {'apiVersion':'batch/v1','kind':'Job','metadata':{'name':name,'labels':{'app':APP,'changan.io/attempt':a['id']}},
      'spec':{'backoffLimit':0,'activeDeadlineSeconds':params['attempt_timeout']+30,
       'template':{'metadata':{'labels':{'app':APP,'changan.io/attempt':a['id']}},
        'spec':{'restartPolicy':'Never','automountServiceAccountToken':False,
         'imagePullSecrets':[{'name':workload['image_pull_secret']}] if workload.get('image_pull_secret') else [],
         'nodeSelector':{LABEL:a['node_id'],'kubernetes.io/arch':workload['architecture']},
         'affinity':{'nodeAffinity':{'requiredDuringSchedulingIgnoredDuringExecution':{'nodeSelectorTerms':[{'matchFields':[{'key':'metadata.name','operator':'In','values':[workload['kube_node']]}]}]}}},
         'terminationGracePeriodSeconds':10,
         'securityContext':{'runAsUser':10001,'runAsGroup':10001,'runAsNonRoot':True,'fsGroup':10001,'seccompProfile':{'type':'RuntimeDefault'}},
         'containers':[{'name':'video','image':workload['image'],'imagePullPolicy':'IfNotPresent',
          'env':[{'name':'POD_UID','valueFrom':{'fieldRef':{'fieldPath':'metadata.uid'}}},
                 {'name':'POD_NAME','valueFrom':{'fieldRef':{'fieldPath':'metadata.name'}}},
                 {'name':'KUBE_NODE_NAME','valueFrom':{'fieldRef':{'fieldPath':'spec.nodeName'}}}],
          'resources':{'requests':{'cpu':'1','memory':str(max(512,workload.get('container_memory_floor_mb',0),params['min_memory_mb']))+'Mi'},
                       'limits':{'cpu':'2','memory':str(max(1024,workload.get('container_memory_floor_mb',0),params['min_memory_mb']))+'Mi'}},
          'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},
          'volumeMounts':[{'name':'payload','mountPath':'/run/task','readOnly':True},{'name':'work','mountPath':'/work'},{'name':'tmp','mountPath':'/tmp'}]}],
         'volumes':[{'name':'payload','secret':{'secretName':name,'defaultMode':288}},
                    {'name':'work','emptyDir':{'sizeLimit':'2Gi'}},{'name':'tmp','emptyDir':{'sizeLimit':'128Mi'}}]}}}}


def generic_job_manifest(a, workload, params):
    """A registered application Job. The application image is already responsible for
    speaking the platform protocol; no user-supplied task command reaches this path."""
    manifest = job_manifest(a, workload, params)
    for meta in (manifest['metadata'], manifest['spec']['template']['metadata']):
        meta['labels'].update({'app':'changan-generic','changan.io/application':workload['public_id']})
    spec = manifest['spec']['template']['spec']; container = spec['containers'][0]
    container['name'] = 'generic'
    container['command'] = list(workload['command'])
    if workload.get('args'): container['args'] = list(workload['args'])
    policy = workload.get('resource_policy', {})
    cpu = str(params.get('min_cpu_cores', policy.get('min_cpu_cores', 1)))
    memory = str(max(256, params.get('min_memory_mb', policy.get('min_memory_mb', 4096)))) + 'Mi'
    workspace = str(max(1, params.get('workspace_gb', policy.get('workspace_gb', 16)))) + 'Gi'
    container['resources'] = {'requests': {'cpu':cpu, 'memory':memory, 'ephemeral-storage':workspace},
                              'limits': {'cpu':cpu, 'memory':memory, 'ephemeral-storage':workspace}}
    env = container['env']
    env.extend([{'name':'CHANGAN_TASK_PAYLOAD','value':'/run/task/payload.json'},
                {'name':'CHANGAN_TASK_BASE_URL','value':workload['base_url']},
                {'name':'CHANGAN_TASK_ATTEMPT_TOKEN','value':a['token']},
                {'name':'CHANGAN_TASK_POD_UID','valueFrom':{'fieldRef':{'fieldPath':'metadata.uid'}}},
                {'name':'HOME','value':'/work'}, {'name':'TMPDIR','value':'/tmp'}])
    if policy.get('backend') == 'gpu' or params.get('min_gpu_count', 0):
        spec['runtimeClassName'] = 'nvidia'
        count = str(max(1, int(params.get('min_gpu_count', policy.get('min_gpu_count', 1)))))
        container['resources']['requests']['nvidia.com/gpu'] = count
        container['resources']['limits']['nvidia.com/gpu'] = count
    mounts=[{'name':'payload','mountPath':'/run/task','readOnly':True},{'name':'work','mountPath':'/work'},{'name':'tmp','mountPath':'/tmp'}]
    agent_env=[{'name':'POD_UID','valueFrom':{'fieldRef':{'fieldPath':'metadata.uid'}}},
               {'name':'POD_NAME','valueFrom':{'fieldRef':{'fieldPath':'metadata.name'}}},
               {'name':'KUBE_NODE_NAME','valueFrom':{'fieldRef':{'fieldPath':'spec.nodeName'}}}]
    spec['initContainers']=[{'name':'generic-inputs','image':workload['agent_image'],'imagePullPolicy':'IfNotPresent',
        'command':['python3','-u','/opt/changan/generic_agent.py'],'args':['--prepare'],'env':agent_env,
        'resources':{'requests':{'cpu':'50m','memory':'128Mi'},'limits':{'cpu':'250m','memory':'256Mi'}},
        'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},
        'volumeMounts':mounts}]
    spec['containers'].append({'name':'generic-agent','image':workload['agent_image'],'imagePullPolicy':'IfNotPresent',
        'command':['python3','-u','/opt/changan/generic_agent.py'],'args':['--watch'],'env':agent_env,
        'resources':{'requests':{'cpu':'50m','memory':'128Mi'},'limits':{'cpu':'250m','memory':'256Mi'}},
        'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},
        'volumeMounts':mounts})
    return manifest


def session_manifest(session, workload, params, remaining_seconds):
    """One pinned Job for the whole task/node session; segment retries are business-owned."""
    manifest=job_manifest(session,workload,params)
    labels={'app':APP,'changan.io/session':session['id'],'changan.io/task':session['task_id']}
    manifest['metadata']['labels']=labels
    manifest['spec']['template']['metadata']['labels']=dict(labels)
    manifest['spec']['activeDeadlineSeconds']=max(30,int(remaining_seconds)+30)
    if workload.get('gpu_access'):
        spec=manifest['spec']['template']['spec']
        spec['runtimeClassName']='nvidia'
        if workload.get('gpu_supplemental_groups'):
            spec['securityContext']['supplementalGroups']=list(workload['gpu_supplemental_groups'])
        resources=spec['containers'][0]['resources']
        resources['requests']['nvidia.com/gpu']='1'
        resources['limits']['nvidia.com/gpu']='1'
        apply_cuda_cache(spec,workload.get('cuda_cache') or {})
    return manifest


CUDA_CACHE_MOUNT='/cache/cuda'


def apply_cuda_cache(spec,cache):
    """Give CUDA a writable JIT cache. HOME=/ is read-only, so the driver default never persists.

    The prebuilt CUDA kernels lack native SASS for some GPUs (RTX 5090/sm_120 here), so the
    driver JIT-compiles PTX on first use. Without a writable cache every new Pod repeats that
    work (measured 55-78 s). A node-local hostPath keeps the result across task-scoped Pods;
    without one, an emptyDir still makes the cache valid for the Pod lifetime.
    """
    container=spec['containers'][0]
    host_path=cache.get('host_path')
    volume={'name':'cuda-cache','hostPath':{'path':host_path,'type':'Directory'}} if host_path else {'name':'cuda-cache','emptyDir':{'sizeLimit':'1Gi'}}
    spec['volumes'].append(volume)
    container['volumeMounts'].append({'name':'cuda-cache','mountPath':CUDA_CACHE_MOUNT})
    container['env']+= [{'name':'CUDA_CACHE_PATH','value':CUDA_CACHE_MOUNT},
                        {'name':'CUDA_CACHE_MAXSIZE','value':str(int(cache.get('max_bytes',1024**3)))}]
