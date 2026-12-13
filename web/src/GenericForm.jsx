import React, {useEffect, useState} from 'react';
import {TypeSelect} from './MappingTask';
import NodeScope from './NodeScope';

const defaults = fields => Object.fromEntries(Object.entries(fields).map(([k, f]) => [k, f.default]));

function Fields({fields, values, update}) {
  return Object.entries(fields).map(([key, f]) => <label key={key}>{f.title}
    {f.enum ? <select value={values[key]} onChange={e=>update(key,e.target.value)}>
      {f.enum.map((v,i)=><option key={v} value={v}>{f.enum_labels?.[i]||v}</option>)}
    </select> : <input type="number" required min={f.minimum} max={f.maximum}
      step={f.type==='integer'?1:'any'} value={values[key]}
      onChange={e=>update(key,e.target.value===''?'':Number(e.target.value))}/>}
  </label>);
}

export default function GenericForm({applications,...props}) {
  const [id,setId]=useState(applications.find(a=>a.enabled)?.id);
  const app=applications.find(a=>a.id===id);
  return <BatchForm key={id} {...props} app={app} applications={applications} select={setId}/>;
}

function BatchForm({app,applications,select,onCreate,onType,onClose,request,templates,initialNodes}) {
  const [role,input]=Object.entries(app.input_schema.properties)[0];
  const fields=app.parameter_schema.properties;
  const {backend,...budgets}=app.resource_policy;
  const [datasets,setDatasets]=useState([]), [source,setSource]=useState('');
  const [busy,setBusy]=useState(false), [error,setError]=useState('');
  const [name,setName]=useState(app.name), [mode,setMode]=useState('auto');
  const [algorithm,setAlgorithm]=useState('resource_aware');
  const [parameters,setParameters]=useState(()=>defaults(fields));
  const [resources,setResources]=useState(()=>({...defaults(budgets),backend:backend.default,node_ids:initialNodes.slice(0,1)}));
  const updateResource=(k,v)=>setResources(s=>({...s,[k]:v}));
  useEffect(()=>{
    let live=true;
    request('/api/datasets').then(rows=>{if(live){setDatasets(rows);setSource(current=>current||(rows.length===1?rows[0].id:''))}})
      .catch(e=>{if(live)setError(e.message)});
    return ()=>{live=false};
  },[request]);
  const selected=datasets.find(d=>d.id===source);
  const payload={task_type:'generic',application_id:app.id,application_version:app.version,
    name,inputs:{[role]:source},parameters,resources,scheduler_algorithm:algorithm};
  async function upload(e){
    const file=e.target.files?.[0]; if(!file)return;
    e.target.value='';setBusy(true);setError('');
    try {
      const data=new FormData();data.append('file',file);
      const row=await request('/api/datasets',{method:'POST',body:data});
      setDatasets(await request('/api/datasets'));setSource(row.id);
    } catch(e){setError(e.message)} finally{setBusy(false)}
  }
  async function submit(e){
    e.preventDefault();setBusy(true);setError('');
    try{await onCreate(payload)}catch(e){setError(e.message);setBusy(false)}
  }
  return <div className="modal-backdrop" onClick={onClose}>
    <form className="modal" onClick={e=>e.stopPropagation()} onSubmit={submit}>
      <div className="modal-head"><div><span className="eyebrow">BATCH JOB · {app.version}</span><h2>新建通用任务</h2></div>
        <button type="button" className="icon-button" onClick={onClose} aria-label="关闭">×</button></div>
      <div className="form-grid"><TypeSelect templates={templates} value="generic" onChange={onType}/>
        <label>已登记应用<select value={app.id} onChange={e=>select(e.target.value)}>
          {applications.map(a=><option key={a.id} value={a.id} disabled={!a.enabled}>{a.name} v{a.version}</option>)}
        </select></label></div>
      <p className="note">{app.description}</p>
      <label>任务名称<input required maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></label>
      <label>{input.title}<select required value={source} onChange={e=>setSource(e.target.value)}>
        <option value="">选择已登记数据集</option>
        {datasets.map(d=><option key={d.id} value={d.id}>{d.name} · {d.image_count} 张</option>)}
      </select></label>
      <div className="input-source"><div><strong>{selected?`${selected.image_count} 张源照片`:'上传照片 ZIP'}</strong>
        <small>{selected?`${(selected.bytes/1048576).toFixed(1)} MiB · SHA256 ${selected.sha256.slice(0,16)}…`:'请将原照片放在 images/ 或 park22/ 目录内'}</small></div>
        <label className="button">上传照片包<input hidden type="file" accept=".zip" disabled={busy} onChange={upload}/></label></div>
      <div className="form-grid">
        <Fields fields={fields} values={parameters} update={(k,v)=>setParameters(s=>({...s,[k]:v}))}/>
        <Fields fields={budgets} values={resources} update={updateResource}/>
        <label>调度算法<select value={algorithm} onChange={e=>setAlgorithm(e.target.value)}>
          <option value="resource_aware">资源与网络感知</option><option value="round_robin">可行节点轮询</option>
        </select></label>
      </div>
      <NodeScope request={request} params={{...resources,source}} setField={updateResource}
        previewParams={{...payload,resources:{...resources,node_ids:[]}}} inputBytes={selected?.bytes||0}
        single showCapacity={false} onMode={setMode}/>
      {error&&<div className="error">{error}</div>}
      <div className="modal-footer"><button type="button" onClick={onClose}>取消</button>
        <button className="primary" disabled={!selected||busy||(mode==='manual'&&!resources.node_ids.length)}>
          {busy?'正在处理…':'创建并运行'}</button></div>
    </form>
  </div>;
}
