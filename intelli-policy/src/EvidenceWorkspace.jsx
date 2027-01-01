import React, {useEffect, useRef, useState} from 'react';
import './EvidenceWorkspace.css';

const API_BASE=import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const EXAMPLES=[
 {label:'完整历史算例',mode:'estimate',q:'2025年2月1日购买电冰箱，1级能效，5000元，补贴多少？'},
 {label:'缺少必要字段',mode:'estimate',q:'我想买一台5000元的冰箱，能补贴多少？'},
 {label:'品类与金额冲突',mode:'estimate',q:'2025年2月1日购买冰箱或空调，1级能效，3000元或5000元，补贴多少？'},
 {label:'过期／未知政策',mode:'estimate',q:'2026年12月31日购买电冰箱，1级能效，5000元，补贴多少？'},
 {label:'检索资格领取原文',mode:'documents',q:'济南市家电补贴资格如何领取？'},
 {label:'检索数码归档原文',mode:'documents',q:'济南市手机购新补贴的申请资格如何领取？'},
];
const LABELS={historical_estimate:'历史算例已核验',missing_facts:'缺少必要事实',conflicting_facts:'事实存在冲突',outside_verified_period:'超出已核验日期',unverified_rule:'规则无法核验',source_unavailable:'来源不可核验',archive_only:'已找到历史条款',no_relevant_archive:'未找到可核验条款'};
const OPS={complete:'完成',blocked:'受阻',not_evaluated:'未计算',requires_official_check:'需官方核验'};
const EMPTY={product_category:'',purchase_date:'',energy_level:'',purchase_amount:''};
const FIELDS=[['product_category','产品品类'],['purchase_date','实际购买日期'],['energy_level','能效等级'],['purchase_amount','优惠后成交价（元）']];
function reviewed(value){return value?.status==='historical_estimate'&&typeof value.historical_amount==='number'&&Number.isFinite(value.historical_amount)&&value.eligibility?.state==='unknown'&&value.formula;}
function money(n){return typeof n==='number'&&Number.isFinite(n)?'¥'+n.toLocaleString('zh-CN',{maximumFractionDigits:2}):'未核验';}
function downloadEvidence(data){
 const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json;charset=utf-8'});
 const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='policy-evidence-'+data.evidence_id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),0);
}
function AuditPanel({data}){
 const [result,setResult]=useState(null),[busy,setBusy]=useState(false);
 const verify=async(evidence=data)=>{
  setBusy(true);setResult(null);
  try{const res=await fetch(API_BASE+'/api/evidence/replay',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({evidence})});
   if(!res.ok)throw Error('replay');setResult(await res.json());
  }catch{setResult({status:'UNKNOWN',explanation:'本地重放服务不可用，未核验。'});}finally{setBusy(false);}
 };
 const load=async(event)=>{
  const f=event.target.files?.[0];event.target.value='';
  if(!f)return;if(f.size>160000){setResult({status:'UNKNOWN',explanation:'证据包过大。'});return;}
  try{await verify(JSON.parse(await f.text()));}catch{setResult({status:'UNKNOWN',explanation:'证据包 JSON 无效。'});}
 };
 const relations={archive_category_scope:'归档品类范围',archive_tier_condition:'历史档位依据',archive_calculation_basis_not_user_price:'公式依据，不证明成交价',archive_publication_and_snapshot_range_not_user_date:'归档发布日期/配置区间，不证明购买日',not_a_verified_personal_fact:'未获得个人事实证明'};
 return <section className="ev-card ev-audit"><h3>字段级来源与审计重放</h3><p>条款支持的是规则，不是你填写的购买事实。摘要是完整性校验，不是数字签名。</p>
 <div className="ev-audit-grid">{FIELDS.map(([k,l])=>{const f=data.field_provenance?.[k];return <div key={k}><strong>{l}</strong><span>{f?.input_origin==='explicit_user_fact'?'用户确认字段':f?.input_origin==='user_question_extraction'?'从问题提取':'未确认'}</span><p>{relations[f?.relation]||'未核验'}</p><small>{f?.citations?.map(x=>x.source_id+' · '+x.reference+' · 第'+x.page+(x.page_end!==x.page?'–'+x.page_end:'')+'页').join('；')||'无条款引用'}</small></div>})}</div>
 <div className="ev-hash">证据包 SHA-256 {data.audit_digest||'未知'}<br/>来源去重：{data.source_integrity?.unique_sources??0} 条 · {data.source_integrity?.status||'未知'}</div>
 <div className="ev-replay-actions"><button className="ev-secondary" disabled={busy} onClick={()=>verify()}>重放本次证据</button><label className="ev-secondary">选择证据 JSON 重放<input aria-label="上传审计证据JSON" type="file" accept=".json,application/json" disabled={busy} onChange={load}/></label></div>
 {result&&<div role="status" className={'ev-replay '+(result.status==='REPRODUCED'?'ok':'bad')}><strong>{result.status==='REPRODUCED'?'重放一致':'无法核验（UNKNOWN）'}</strong><p>{result.explanation}</p></div>}
 </section>;
}
function Result({data}){
 const ok=reviewed(data);const state=LABELS[data.status]||'证据状态未知';
 return <article className="ev-result" aria-live="polite">
  <section className={'ev-summary '+(ok?'ev-good':'ev-warn')}>
   <div className="ev-kicker">核验结论 <span className="ev-badge">{state}</span></div>
   <h2>{ok?money(data.historical_amount):'未计算金额'}{ok&&<small>（仅历史算例）</small>}</h2>
   <p>{data.summary}</p>
   <div className="ev-unknown">实际资格：<strong>{data.eligibility?.label||'未知'}</strong></div>
   <div className="ev-id">证据编号 {data.evidence_id} · 核验日 {data.assessed_on}</div>
  </section>
  {ok&&<section className="ev-card"><h3>可复算公式</h3><p>{data.formula.expression}</p><div className="ev-formula"><span>{money(data.formula.input_price)} <small>成交价</small></span><b>×</b><span>{(data.formula.nominal_rate*100).toLocaleString('zh-CN')}% <small>归档比例</small></span><b>→</b><span>{money(data.formula.uncapped)} <small>未封顶</small></span></div><div className="ev-caps">单件上限 {money(data.formula.cap)} · 历史测算 <strong>{money(data.formula.historical_estimate)}</strong> · 依据 {data.formula.source_id}</div></section>}
  <AuditPanel key={data.evidence_id} data={data}/>
  <section className="ev-card"><h3>核验操作记录 <small>可观察步骤，不代表模型推理</small></h3><ol className="ev-steps">{data.operations.map((op,i)=><li key={i}><span className={'ev-step-dot '+op.status}>{i+1}</span><div><strong>{op.operation}</strong><span className={'ev-chip '+op.status}>{OPS[op.status]||op.status}</span><p>{op.detail}</p></div></li>)}</ol></section>
  <section className="ev-card"><h3>官方原文证据 <small>{data.sources.length} 条本地匹配</small></h3>{data.sources.length===0&&<p>无可核验原文，不能据此得出金额或资格结论。</p>}{data.sources.map(s=><details key={s.id} className="ev-source"><summary><span className="ev-source-id">{s.id}</span><div><strong>{s.clause} · 第 {s.page}{s.page_end&&s.page_end!==s.page?'–'+s.page_end:''} 页</strong><p>{s.reference} · {s.published} · 历史档案</p></div><span>展开原文</span></summary><h4>{s.title}</h4><p>{s.issuer} · {s.reference}</p><blockquote>{s.excerpt}</blockquote><div className="ev-hash">匹配词 {s.matched_terms.join('、')||'核算必要条款'}<br/>原文 SHA-256 {s.source_sha256}</div></details>)}</section>
  <section className="ev-card"><h3>办理前仍需核验</h3><ul className="ev-list">{data.eligibility.required_checks.map(x=><li key={x}>{x}</li>)}</ul><details><summary>证据范围与限制</summary><ul className="ev-list">{data.limitations.map(x=><li key={x}>{x}</li>)}</ul></details><button className="ev-secondary" onClick={()=>downloadEvidence(data)}>导出本次证据 JSON</button></section>
 </article>
}
export default function EvidenceWorkspace(){
 const [question,setQuestion]=useState(''),[mode,setMode]=useState('estimate'),[data,setData]=useState(null),[busy,setBusy]=useState(false),[err,setErr]=useState(''),[facts,setFacts]=useState(EMPTY),[history,setHistory]=useState([]);
 const request=useRef(null);
 useEffect(()=>()=>request.current?.abort(),[]);
 const show=(next)=>{setData(next);setFacts(Object.fromEntries(FIELDS.map(([k])=>[k,next.inputs?.[k]?.state==='resolved'?String(next.inputs[k].value):''])));};
 const send=async(q=question,m=mode,f=null)=>{
  if(!q.trim()||busy)return;setQuestion(q);setMode(m);setBusy(true);setErr('');request.current?.abort();const controller=new AbortController();request.current=controller;
  try{
   const res=await fetch(API_BASE+'/api/evidence/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,mode:m,facts:f}),signal:controller.signal});
   const body=await res.json();if(!res.ok||body.schema!=='policy-evidence/v1')throw Error('证据服务不可用，请稍后重试。');
   show(body);setHistory(prev=>[body,...prev.filter(x=>x.evidence_id!==body.evidence_id)].slice(0,5));
  }catch(e){if(e.name!=='AbortError'){setData(null);setErr('无法连接证据核验服务。本次未给出任何金额或资格。');}}
  finally{if(!controller.signal.aborted)setBusy(false);}
 };
 const verifyFacts=(e)=>{e.preventDefault();const cleaned={};for(const [k] of FIELDS){if(facts[k].trim()){cleaned[k]=k==='purchase_amount'?Number(facts[k]):facts[k].trim();}}send('按我确认的单件家电事实核验历史归档','estimate',cleaned);};
 return <div className="ev-workspace"><header className="ev-header"><div><div className="ev-kicker">问政济南 / EVIDENCE DESK</div><h1>政策证据问答工作台</h1><p>从问题到官方条款、适用日期、可复算金额与资格缺口。每一步都能核验。</p></div><div className="ev-header-badge"><strong>本地证据模式</strong><span>已审阅 2025 年家电与数码归档 · 当前政策未核验</span></div></header>
 <section className="ev-query ev-card"><div className="ev-mode"><button disabled={busy} className={mode==='estimate'?'active':''} onClick={()=>setMode('estimate')}>家电金额核验</button><button disabled={busy} className={mode==='documents'?'active':''} onClick={()=>setMode('documents')}>归档原文检索</button><span>无需外部模型</span></div>
 <form onSubmit={e=>{e.preventDefault();send();}}><label htmlFor="ev-question">描述你的政策问题</label><textarea id="ev-question" value={question} disabled={busy} onChange={e=>setQuestion(e.target.value)} placeholder="例如：2025年2月1日购买电冰箱，1级能效，5000元，补贴多少？" rows={3} maxLength={2048}/><button className="ev-primary" disabled={busy||!question.trim()}>{busy?'正在核对归档…':'开始证据核验 →'}</button></form>
 <div className="ev-example-label">体验合成案例（不是实际申请）</div><div className="ev-examples">{EXAMPLES.map(x=><button key={x.label} disabled={busy} onClick={()=>send(x.q,x.mode)}>{x.label}</button>)}</div></section>
 {err&&<div role="alert" className="ev-error">{err}</div>}
 <div className="ev-grid"><main>{data?<Result data={data}/>:<section className="ev-card ev-empty"><h2>每个结论都有证据链</h2><p>选择上面的完整、缺失、冲突或者超期案例，对比系统如何检索、拒绝猜测及提供下一步。</p><div className="ev-preview"><span>1 输入字段</span><span>2 版本校验</span><span>3 原文证据</span><span>4 计算或拒绝</span></div></section>}</main>
 <aside className="ev-aside"><section className="ev-card"><h3>确认事实</h3><p>如原问题缺失或冲突，请在这里确认单件商品，不沿用冲突原文。</p>
 {data?.follow_up?.length>0&&<ul className="ev-list ev-questions">{data.follow_up.map(x=><li key={x.field}><strong>{x.state==='conflict'?'冲突：':'缺失：'}{x.label}</strong><br/>{x.question}</li>)}</ul>}
 <form className="ev-facts" onSubmit={verifyFacts}>{FIELDS.map(([k,l])=><label key={k}>{l}{data?.inputs?.[k]&&<span className={'ev-field '+data.inputs[k].state}>{({resolved:'已识别',missing:'待确认',conflict:'存在冲突',not_evaluated:'未核验'})[data.inputs[k].state]}</span>}{k==='energy_level'?<select value={facts[k]} onChange={e=>setFacts(v=>({...v,[k]:e.target.value}))}><option value="">请选择</option>{['1级能效','2级能效','1级水效','无能效'].map(x=><option key={x}>{x}</option>)}</select>:<input type={k==='purchase_date'?'date':k==='purchase_amount'?'number':'text'} min={k==='purchase_amount'?'0.01':undefined} step={k==='purchase_amount'?'0.01':undefined} value={facts[k]} onChange={e=>setFacts(v=>({...v,[k]:e.target.value}))} placeholder={k==='product_category'?'电冰箱':undefined}/>}</label>)}<button className="ev-primary" disabled={busy||!Object.values(facts).some(x=>x.trim())}>用确认字段重新核验</button></form></section>
 <section className="ev-card"><h3>版本与适用范围</h3><dl className="ev-dl"><dt>已审阅起始日</dt><dd>{data?.validity?.reviewed_archive_from||'2025-01-20'}</dd><dt>本地归档配置结束</dt><dd>{data?.validity?.snapshot_period_end||'2025-12-31'}</dd><dt>当前政策</dt><dd>未核验</dd><dt>规则版本</dt><dd>{data?.validity?.schema_version||'2.0'}</dd></dl>{data&&<><p>{data.validity.note}</p><details><summary>版本摘要</summary><p className="ev-hash">{data.validity.snapshot_sha256||'不可核验'}</p><p>{data.validity.snapshot_status}</p></details></>}</section>
 {history.length>0&&<section className="ev-card"><h3>本次会话记录</h3>{history.map(h=><button key={h.evidence_id} className="ev-history" disabled={busy} onClick={()=>{setQuestion(h.question);setMode(h.mode);show(h);}}><strong>{LABELS[h.status]}</strong><span>{h.question}</span></button>)}</section>}</aside></div></div>
}

