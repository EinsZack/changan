import React,{useEffect,useMemo,useState} from 'react';
import {TypeSelect} from './MappingTask';
import NodeScope from './NodeScope';

const defaults=fields=>Object.fromEntries(Object.entries(fields||{}).map(([k,f])=>[k,f.default ?? (f.type==='boolean'?false:f.type==='string'?'':0)]));
function Field({name,spec,value,update,datasets,upload,busy}){
 const title=spec.title||name; const fmt=spec.format;
 if(fmt==='dataset'||fmt==='file') return <label>{title}<select required value={value||''} onChange={e=>update(name,e.target.value)}><option value="">选择已登记数据集</option>{datasets.map(d=><option key={d.id} value={d.id}>{d.name} · {d.image_count} 张 · {(d.bytes/1048576).toFixed(1)} MiB</option>)}</select></label>;
 if(spec.enum) return <label>{title}<select value={value??''} onChange={e=>update(name,e.target.value)}>{spec.enum.map((v,i)=><option key={String(v)} value={v}>{spec.enum_labels?.[i]||v}</option>)}</select></label>;
 if(spec.type==='boolean') return <label className="checkbox"><input type="checkbox" checked={Boolean(value)} onChange={e=>update(name,e.target.checked)}/>{title}</label>;
 if(spec.type==='string') return <label>{title}<input required={spec.default===undefined} value={value??''} onChange={e=>update(name,e.target.value)} placeholder={spec.description||''}/></label>;
 return <label>{title}<input type="number" required={spec.default===undefined} min={spec.minimum} max={spec.maximum} step={spec.type==='integer'?1:'any'} value={value??''} onChange={e=>update(name,e.target.value===''?'':Number(e.target.value))}/></label>;
}
export default function GenericForm({applications,...props}){
 const enabled=applications.filter(a=>a.enabled);const keyOf=a=>`${a.id}@${a.version}`;const [id,setId]=useState(enabled[0]?keyOf(enabled[0]):'');const app=applications.find(a=>keyOf(a)===id&&a.enabled)||enabled[0];
 return app?<BatchForm key={`${app.id}@${app.version}`} {...props} app={app} applications={applications} select={setId}/>:<div className="empty"><h3>暂无已启用的通用应用</h3><p>请先在“通用应用”页面完成登记和启用。</p></div>;
}
function BatchForm({app,applications,select,onCreate,onType,onClose,request,templates,initialNodes}){
 const inputSpecs=app.input_schema?.properties||{}, paramSpecs=app.parameter_schema?.properties||{};const budgetSpecs={
   min_memory_mb:{type:'integer',title:'内存预算（MiB）',default:app.resource_policy?.min_memory_mb||4096,minimum:256,maximum:49152},
   workspace_gb:{type:'integer',title:'工作空间（GiB）',default:app.resource_policy?.workspace_gb||16,minimum:1,maximum:512}};
 const [datasets,setDatasets]=useState([]),[inputs,setInputs]=useState(()=>defaults(inputSpecs)),[parameters,setParameters]=useState(()=>defaults(paramSpecs)),[resources,setResources]=useState(()=>({...defaults(budgetSpecs),backend:typeof app.resource_policy?.backend==='string'?app.resource_policy.backend:(app.resource_policy?.backend?.default||'cpu'),node_ids:initialNodes?.slice(0,1)||[]})),[name,setName]=useState(app.name),[algorithm,setAlgorithm]=useState('resource_aware'),[mode,setMode]=useState('auto'),[busy,setBusy]=useState(false),[error,setError]=useState('');
 useEffect(()=>{request('/api/datasets?generic=true').then(rows=>{setDatasets(rows);setInputs(v=>{const next={...v};Object.entries(inputSpecs).forEach(([k,s])=>{if(s.format==='dataset'&&!next[k]&&rows.length===1)next[k]=rows[0].id});return next})}).catch(e=>setError(e.message))},[request,app.id,app.version]);
 const update=(setter)=>(k,v)=>setter(s=>({...s,[k]:v}));const payload={task_type:'generic',application_id:app.id,application_version:app.version,name,inputs,parameters,resources,scheduler_algorithm:algorithm};
 async function upload(e,key){const file=e.target.files?.[0];if(!file)return;e.target.value='';setBusy(true);try{const data=new FormData();data.append('file',file);const row=await request('/api/datasets?generic=true',{method:'POST',body:data});setDatasets(await request('/api/datasets?generic=true'));setInputs(s=>({...s,[key]:row.id}))}catch(err){setError(err.message)}finally{setBusy(false)}}
 async function submit(e){e.preventDefault();setBusy(true);setError('');try{await onCreate(payload)}catch(err){setError(err.message);setBusy(false)}}
 return <div className="modal-backdrop" onClick={onClose}><form className="modal" onClick={e=>e.stopPropagation()} onSubmit={submit}>
  <div className="modal-head"><div><span className="eyebrow">GENERIC BATCH · {app.version}</span><h2>新建通用任务</h2></div><button type="button" className="icon-button" onClick={onClose} aria-label="关闭">×</button></div>
  <div className="form-grid"><TypeSelect templates={templates} value="generic" onChange={onType}/><label>已登记应用<select value={`${app.id}@${app.version}`} onChange={e=>select(e.target.value)}>{applications.map(a=><option key={`${a.id}@${a.version}`} value={`${a.id}@${a.version}`} disabled={!a.enabled}>{a.name} v{a.version}{!a.enabled?'（未启用）':''}</option>)}</select></label></div>
  <p className="note">{app.description||'由应用登记契约驱动的批处理任务。应用镜像、命令和成果规则已冻结在应用版本中。'}</p><label>任务名称<input required maxLength="120" value={name} onChange={e=>setName(e.target.value)}/></label>
  <section className="form-section"><h3>输入数据</h3><div className="form-grid">{Object.entries(inputSpecs).map(([k,s])=><React.Fragment key={k}><Field name={k} spec={s} value={inputs[k]} update={update(setInputs)} datasets={datasets} busy={busy}/>{(s.format==='dataset'||s.format==='file')&&<label className="button">上传ZIP<input hidden type="file" accept=".zip" disabled={busy} onChange={e=>upload(e,k)}/></label>}</React.Fragment>)}</div></section>
  <section className="form-section"><h3>应用参数</h3><div className="form-grid">{Object.entries(paramSpecs).map(([k,s])=><Field key={k} name={k} spec={s} value={parameters[k]} update={update(setParameters)} datasets={datasets} busy={busy}/>)}</div></section>
  <section className="form-section"><h3>资源与调度</h3><div className="form-grid">{Object.entries(budgetSpecs).map(([k,s])=><Field key={k} name={k} spec={s} value={resources[k]} update={update(setResources)} datasets={datasets} busy={busy}/>)}<label>调度算法<select value={algorithm} onChange={e=>setAlgorithm(e.target.value)}><option value="resource_aware">资源与网络感知</option><option value="round_robin">可行节点轮询</option></select></label></div><NodeScope request={request} params={{...resources,source:Object.values(inputs).find(Boolean)||''}} setField={(k,v)=>setResources(s=>({...s,[k]:v}))} previewParams={{...payload,resources:{...resources,node_ids:[]}}} inputBytes={datasets.find(d=>Object.values(inputs).includes(d.id))?.bytes||0} single showCapacity={false} onMode={setMode}/></section>
  {error&&<div className="error">{error}</div>}<div className="modal-footer"><button type="button" onClick={onClose}>取消</button><button className="primary" disabled={busy||!Object.values(inputs).every(Boolean)||(mode==='manual'&&!resources.node_ids.length)}>{busy?'正在处理…':'创建并运行'}</button></div>
 </form></div>;
}
