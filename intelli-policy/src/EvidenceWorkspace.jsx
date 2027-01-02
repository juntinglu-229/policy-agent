import React, {useEffect,useState,useRef} from 'react';
import './EvidenceWorkspace.css';
import {citizenAnswer} from './citizenAnswer.mjs';
import {versionAuditView} from './versionAuditView.mjs';
import {citizenActionChecklist} from './citizenActionChecklist.mjs';
import {buildChecklistExport} from './citizenChecklistExport.mjs';
import {confirmableCandidates,hasCompleteCandidates} from './candidateConfirmation.mjs';
import {assistanceStatus,assistedRecovery,budgetLabel} from './assistStatus.mjs';
import {browserAssistStorage,readAssistMark,writeAssistMark,clearUnusedMark} from './assistConfirmationState.mjs';
import {officialSourceHref} from './policyLibrary.mjs';

const API_BASE=import.meta.env.VITE_API_BASE_URL||window.location.origin;
const QUICK=[
 {label:'查补贴怎么算',q:'济南家电补贴标准和比例是什么？'},
 {label:'查申请／办理条件',q:'济南家电领取资格有哪些要求？'},
 {label:'查办理流程',q:'济南家电补贴办理流程是什么？'},
 {label:'比较家电和数码政策',q:'家电与数码补贴标准有什么区别？'},
];
const officialSummary=s=>['official_html_summary','official_pdf_summary'].includes(s?.source_format);
const OPS={complete:'完成',blocked:'受阻',not_evaluated:'未计算',requires_official_check:'需官方核验'};
const EMPTY={product_category:'',purchase_date:'',energy_level:'',purchase_amount:''};
const FIELDS=[['product_category','产品品类'],['purchase_date','实际购买日期'],['energy_level','能效等级'],['purchase_amount','优惠后成交价（元）']];
function reviewed(value){return value?.status==='historical_estimate'&&typeof value.historical_amount==='number'&&Number.isFinite(value.historical_amount)&&value.eligibility?.state==='unknown'&&value.formula;}
function money(n){return typeof n==='number'&&Number.isFinite(n)?'¥'+n.toLocaleString('zh-CN',{maximumFractionDigits:2}):'未核验';}
function downloadChecklist(data){
 const blob=new Blob(['\uFEFF',buildChecklistExport(data)],{type:'text/plain;charset=utf-8'});
 const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='policy-checklist.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),0);
}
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
function VersionAuditSummary({data}){
 const v=versionAuditView(data?.selection?.version_audit);if(!v)return null;
 return <section aria-label="政策版本核对" className="mt-3 p-3 bg-white/75 rounded-lg border border-slate-200 text-sm leading-6 text-slate-700 break-words"><h3 className="font-semibold text-slate-800">政策版本：{v.label}</h3><p>本次询问年份：{v.requested}</p>{v.sourceLines.map((line,i)=><p key={'source-'+i}>{line}</p>)}{v.boundaryLines.length>0&&<details className="mt-2"><summary className="cursor-pointer font-medium text-slate-700">查看适用时间与截止区别</summary><ul className="list-disc pl-5">{v.boundaryLines.map((line,i)=><li key={i}>{line}</li>)}</ul></details>}{v.conflicts.map((line,i)=><p key={'conflict-'+i} className="text-amber-800">{line}</p>)}{v.missing&&<p className="text-amber-800">{v.missing}</p>}</section>;
}
function OnlineGuide({data}){
 const g=data?.online_guidance;if(!g)return null;
 const labels={product_category:'产品品类',purchase_date:'实际购买日期',energy_level:'能效等级',purchase_amount:'优惠后成交价'};
 if(!['online_verified','mock_verified'].includes(g.state))return <p role="status" className="text-sm mt-2 text-slate-600">{g.code==='privacy_scope'?'本轮未将问题发送至外部模型，以下为本地已核验的政策依据和办理建议。':g.code==='already_attempted'?'本轮未重复发送模型请求，以下为已核验的办理建议。':g.code==='provider_timeout'?'智能咨询等待超时，本轮未自动重试，以下为本地已核验的政策依据和办理建议。':'本轮智能咨询暂未连接或没有通过核验，以下为已核验的政策依据和办理建议；未自动重复请求。'}</p>;
 const a=typeof g.action==='string'?g.action:'';
 const field=a.startsWith('confirm:')?labels[a.slice(8)]:null;
 const source=a.startsWith('review:')?data.sources.find(s=>s.id===a.slice(7)):null;
 const focus=data.sources.find(s=>s.id===g.focus);
 return <div aria-label="智能咨询引导" className="mt-2 text-sm text-slate-700"><strong>{g.state==='mock_verified'?'本机合成引导：':'智能咨询建议：'}</strong>{field?'先确认'+field+'，避免把未确认信息当成办理事实。':source?'先核对下方政策依据：'+source.reference+'。':'先向官方核对本次情况及实际适用条件。'}{focus&&focus.id!==source?.id&&<p>本次重点：{focus.reference}。</p>}</div>;
}
function Result({data,onOpenSource,onSave,onSupplement,onContinue,onEdit,saved}){
 const view=citizenAnswer(data),hasEstimate=reviewed(data),ok=hasEstimate&&view.kind==='estimate';
 const checklist=citizenActionChecklist(data);
 return <article className="ev-result" aria-live="polite" id="consultation-result">
 <section className={'ev-summary '+(ok?'ev-good':view.kind==='unknown'||view.kind==='missing'?'ev-warn':'ev-good')}>
 <div className="ev-kicker">{ok?'历史估算':view.kind==='missing'?'待补充信息':view.kind==='unknown'?'暂未确认':'咨询结果'}</div>
 <h2 className="!text-2xl">{view.title}</h2><OnlineGuide data={data}/><p>{view.lead}</p>
 <div className="ev-unknown"><strong>适用范围：</strong>{view.scope}</div>{data.sources.length===0&&<p className="ev-no-source">本轮没有可核验来源，不给出金额或资格结论。请补充具体年份和办理事项，或向主管部门核实原始文件。</p>}<div className="ev-next-step"><strong className="text-sm text-slate-800">接下来可以做什么</strong><p>{view.next}</p></div>
 <section className="mt-3 p-3 bg-white/75 rounded-lg border border-slate-200" aria-label="办理动作清单"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold text-slate-800 text-sm">办理动作清单</h3><button type="button" className="ev-secondary !mt-0" onClick={()=>downloadChecklist(data)}>下载办理核对清单（TXT）</button></div><div className="grid gap-3 mt-2 text-sm leading-6 text-slate-700"><div><strong>{data.selection?.kind==='versioned_policy'?'已核对的办理要点（按所引年度或层级）':'已核实的历史动作'}</strong>{checklist.verified.length?<ul className="list-disc pl-5">{checklist.verified.map((x,i)=><li key={`${x.source_id}-${i}`}>{x.text} <span className="text-slate-500">（依据 {x.source_id}）</span></li>)}</ul>:<p>本轮没有可从已核条款确认的办理动作。</p>}</div><div><strong>待补材料或信息</strong>{checklist.missing.length?<p>{checklist.missing.join('、')}</p>:<p>本轮没有必须补填的测算字段；完整办理材料清单仍需官方确认。</p>}</div><div><strong>需官方确认</strong><ul className="list-disc pl-5">{checklist.official.map((x,i)=><li key={i}>{x}</li>)}</ul></div></div></section>
 <VersionAuditSummary data={data}/>
 {data.selection?.kind!=='versioned_policy'&&view.blocks.map(block=><div key={block.id} className="mt-4"><h3 className="font-semibold text-slate-800 text-sm mb-2">{block.label}</h3>{block.ordered?<ol className="list-decimal pl-6 space-y-2 text-sm leading-7 text-slate-700">{block.lines.map((line,i)=><li key={i}>{line}</li>)}</ol>:<ul className="list-disc pl-6 space-y-2 text-sm leading-7 text-slate-700">{block.lines.map((line,i)=><li key={i}>{line}</li>)}</ul>}</div>)}
 <div className="flex flex-wrap gap-2 mt-4">{view.kind==='missing'&&onSupplement&&<button className="ev-primary" onClick={onSupplement}>补充购买信息</button>}{ok&&<><button className="ev-primary" disabled={saved} onClick={onSave}>{saved?'已保存到我的方案':'保存估算'}</button>{onEdit&&<button className="ev-secondary !mt-0" onClick={onEdit}>修改购买信息</button>}</>}<button className="ev-secondary !mt-0" onClick={onContinue}>继续咨询</button></div></section>
 {<details className="ev-card"><summary className="cursor-pointer font-semibold text-sm text-slate-700">{hasEstimate?'查看政策依据与计算过程':'查看政策依据'}</summary><div className="space-y-3 mt-3">
  {hasEstimate&&<section className="ev-card"><h3>可复算公式</h3><p>{data.formula.expression}</p><div className="ev-formula"><span>{money(data.formula.input_price)} <small>成交价</small></span><b>×</b><span>{(data.formula.nominal_rate*100).toLocaleString('zh-CN')}% <small>归档比例</small></span><b>→</b><span>{money(data.formula.uncapped)} <small>未封顶</small></span></div><div className="ev-caps">单件上限 {money(data.formula.cap)} · 历史测算 <strong>{money(data.formula.historical_estimate)}</strong> · 依据 {data.formula.source_id}</div></section>}
  {data.selection?.kind==='versioned_policy'&&view.blocks.map(block=><div key={block.id} className="mt-4"><h3 className="font-semibold text-slate-800 text-sm mb-2">{block.label}</h3>{block.ordered?<ol className="list-decimal pl-6 space-y-2 text-sm leading-7 text-slate-700">{block.lines.map((line,i)=><li key={i}>{line}</li>)}</ol>:<ul className="list-disc pl-6 space-y-2 text-sm leading-7 text-slate-700">{block.lines.map((line,i)=><li key={i}>{line}</li>)}</ul>}</div>)}
  <section className="ev-card"><h3>政策来源 <small>{data.sources.length} 条本地匹配</small></h3>{data.sources.length===0&&<p>无可核验原文，不能据此得出金额或资格结论。</p>}{data.sources.map(s=><details key={s.id} className="ev-source"><summary><span className="ev-source-id">{s.id}</span><div><strong>{officialSummary(s)?s.section:`${s.clause} · 第 ${s.page}${s.page_end&&s.page_end!==s.page?'–'+s.page_end:''} 页`}</strong><p>{s.reference} · {s.published} · {officialSummary(s)?`${s.policy_year||2026} ${s.policy_year===2027?'国家层面':''}已核官方${s.source_format==='official_pdf_summary'?'PDF':'网页'}摘要`:'2025 历史档案'}</p></div><span>{officialSummary(s)?'展开官方来源':'展开原文'}</span></summary><h4>{s.title}</h4><p>{s.issuer} · {s.reference}</p>{officialSummary(s)?<><p>已核对官方来源摘要（非逐字全文），获取时间：{s.retrieved_at}</p><blockquote>{s.excerpt}</blockquote>{officialSourceHref(s)&&<a className="ev-secondary inline-block" href={officialSourceHref(s)} target="_blank" rel="noopener noreferrer">{s.policy_year===2027?'查看国家发展改革委官方原文':'查看济南市商务局官方原文'}</a>}<button className="ev-secondary" onClick={()=>onOpenSource(s)}>在政策库查看</button></>:<><blockquote>{s.excerpt}</blockquote><button className="ev-secondary" onClick={()=>onOpenSource(s)}>在政策库查看</button></>}<div className="ev-hash">匹配词 {s.matched_terms?.join('、')||'核算必要条款'}<br/>{officialSummary(s)?s.source_format==='official_pdf_summary'?'抓取时PDF':'抓取时HTML':'原文'} SHA-256 {s.source_sha256}</div></details>)}</section>
  <details className="ev-card"><summary className="cursor-pointer text-sm font-semibold">更多核验记录和审计重放</summary>
  <details className="ev-card"><summary className="cursor-pointer text-sm font-semibold">字段级来源与审计重放</summary><p>审计包保留原始检索记录；结论依据见本轮选中原文。</p><AuditPanel key={data.evidence.evidence_id} data={data.evidence}/></details>
  <section className="ev-card"><h3>核验操作记录 <small>可观察步骤，不代表模型推理</small></h3><ol className="ev-steps">{data.operations.map((op,i)=><li key={i}><span className={'ev-step-dot '+op.status}>{i+1}</span><div><strong>{op.operation}</strong><span className={'ev-chip '+op.status}>{OPS[op.status]||op.status}</span><p>{op.detail}</p></div></li>)}</ol></section>
  <section className="ev-card"><h3>办理前仍需核验</h3><ul className="ev-list">{data.eligibility.required_checks.map(x=><li key={x}>{x}</li>)}</ul><details><summary>证据范围与限制</summary><ul className="ev-list">{data.limitations.map(x=><li key={x}>{x}</li>)}</ul></details><button className="ev-secondary" onClick={()=>downloadEvidence(data.evidence)}>导出本次证据 JSON</button></section></details></div></details>}
 </article>;
}
function AssistanceStatus({health,onRefresh}){
 const status=assistanceStatus(health);
 return <details className="ev-assist-status" aria-label="在线辅助状态">
  <summary><span className={'ev-assist-dot '+status.tone} aria-hidden="true"/><span>{status.label}</span><span className="ev-assist-summary-hint">查看说明</span></summary>
  <div className="ev-assist-status-body"><p>{status.detail}</p>{status.budget!==null&&status.budget!==undefined&&<p>独立预算上限：<strong>{budgetLabel(status.budget)}</strong>（模拟时不产生模型费用）</p>}
  <p>先获得本地政策答复，再决定是否预览辅助内容。系统不会自动发送；刷新只检查本机，不验证真实模型连接。</p>
  <details><summary>如何配置线上辅助？</summary><p>仅本机拥有者可以配置独立预算、官方模式和专用凭证，配置后需重启服务。不要在咨询框粘贴密钥或身份信息。本页不读取或保存密钥，不启动付费测试。</p></details>
  <button type="button" className="ev-secondary" disabled={health?.checking} onClick={onRefresh}>更新本机状态</button></div>
 </details>;
}
export default function EvidenceWorkspace({controller}){
 const {session,store,storageError,health,refreshHealth,updateQuestion,setGuideYear,retry,cancelWait,editField,confirmFields,newChat,selectSession,deleteSession,selectEvidence,ask,save,openSource}=controller;
 const [ack,setAck]=useState(''),[manualEdit,setManualEdit]=useState(''),[assist,setAssist]=useState(null),[assistBusy,setAssistBusy]=useState(false),assistGeneration=useRef(0),assistFlight=useRef(false);
 const question=session.question,busy=!!session.pending,err=session.error||store.storageWarning||storageError,facts={...EMPTY,...session.confirmed_facts};
 const latest=session.messages.at(-1)?.role==='assistant'?session.messages.at(-1):null;
 const pendingInfo=latest?.data.required_facts?.length&&citizenAnswer(latest.data).kind==='missing'&&(!session.evidence||session.evidence.id===latest.id)?latest:null;
 const pendingYear=!!pendingInfo&&['year_missing','current'].includes(pendingInfo.data.selection?.decision);
 const planEditing=question==='请按修改后的条件重算';const editing=planEditing||manualEdit===session.id;
 const activeForm=!busy&&(editing||!!pendingInfo);const formFields=editing?FIELDS:FIELDS.filter(([k])=>pendingInfo?.data.required_facts.includes(k));
 const candidates=confirmableCandidates(pendingInfo?.data,pendingInfo?.input?.facts);
 const completeCandidates=hasCompleteCandidates(candidates);
 const allCandidatesFilled=completeCandidates&&Object.entries(candidates).every(([k,v])=>String(facts[k])===v);
 const displayMessage=session.evidence||(!busy&&!editing?pendingInfo:null),data=displayMessage?.data||null;
 const assistKey=session.id+':'+(displayMessage?.id||'');
 const confirmationMark=readAssistMark(browserAssistStorage(),assistKey);
 const remembered=displayMessage&&confirmationMark!=='none'?{key:assistKey,state:'fallback',stage:'confirm',code:confirmationMark==='settled'?'client_confirmation_settled':confirmationMark==='unavailable'?'client_confirmation_record_unavailable':'client_confirmation_unknown'}:null;
 const activeAssist=assist?.key===assistKey?assist:remembered;
 const availability=assistanceStatus(health);
 const recovery=activeAssist?.state==='fallback'?assistedRecovery(activeAssist.code,activeAssist.stage):null;
 useEffect(()=>{assistGeneration.current+=1;return()=>{assistGeneration.current+=1}},[assistKey,question]);
 const withdrawTicket=async(ticket)=>{if(ticket)await fetch(`${API_BASE}/api/assist/cancel`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ticket})}).catch(()=>{})};
 useEffect(()=>{if(assist?.state==='preview'&&(assist.key!==assistKey||question.trim())){withdrawTicket(assist.ticket);setAssist(null)}},[assist,assistKey,question]);
 const previewAssist=async()=>{
  if(!data||assistFlight.current||!availability.canPreview||viewingHistory||(activeAssist&&!recovery?.canPreviewAgain))return;
  assistFlight.current=true;setAssistBusy(true);const generation=assistGeneration.current;
  try{const response=await fetch(`${API_BASE}/api/assist/preview`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:data.question,mode:data.mode,facts:displayMessage.input.facts})});const result=await response.json();if(!response.ok||!['preview','fallback'].includes(result?.state))throw Error('invalid_preview');
   if(generation!==assistGeneration.current){if(result.state==='preview')withdrawTicket(result.ticket);return}setAssist({key:assistKey,...result,stage:'preview'});
  }catch{if(generation===assistGeneration.current)setAssist({key:assistKey,state:'fallback',code:'service_unavailable',stage:'preview'})}finally{assistFlight.current=false;setAssistBusy(false)}
 };
 const cancelAssist=async()=>{const current=activeAssist;assistGeneration.current+=1;setAssist(null);await withdrawTicket(current?.ticket)};
 const confirmAssist=async()=>{
  if(activeAssist?.state!=='preview'||assistFlight.current||viewingHistory||!availability.canPreview)return;
  const markerStorage=browserAssistStorage();
  // Persist only a message-local confirmation marker before any confirmation can be sent.
  if(readAssistMark(markerStorage,assistKey)!=='none'||!writeAssistMark(markerStorage,assistKey,'pending')){setAssist({key:assistKey,state:'fallback',code:'client_confirmation_record_unavailable',stage:'confirm'});return}
  assistFlight.current=true;setAssistBusy(true);const current=activeAssist,generation=assistGeneration.current;
  try{const response=await fetch(`${API_BASE}/api/assist/confirm`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ticket:current.ticket,digest:current.digest})});const result=await response.json();if(!response.ok||!['online_verified','mock_verified','fallback'].includes(result?.state))throw Error('invalid_confirmation');
   if(result.state==='online_verified'||result.state==='mock_verified')writeAssistMark(markerStorage,assistKey,'settled');
   else if(result.code==='preview_expired_unused'){if(!clearUnusedMark(markerStorage,assistKey))result.code='client_confirmation_record_unavailable'}
   else writeAssistMark(markerStorage,assistKey,'blocked');
   if(generation===assistGeneration.current)setAssist({key:assistKey,...result,stage:'confirm'});
  }catch{writeAssistMark(markerStorage,assistKey,'blocked');if(generation===assistGeneration.current)setAssist({key:assistKey,state:'fallback',code:'service_unavailable',stage:'confirm'})}finally{assistFlight.current=false;setAssistBusy(false)}
 };
 const viewingHistory=!!displayMessage&&(displayMessage.id!==latest?.id||!!question.trim());
 const formToken=values=>session.id+':'+(pendingInfo?.id||'edit')+':'+JSON.stringify(values);
 const formKey=formToken(session.confirmed_facts);
 const acceptCandidate=key=>{if(key in candidates){confirmFields({[key]:candidates[key]});setAck('')}};
 const acceptAllCandidates=()=>{if(completeCandidates){const next=confirmFields(candidates);setAck(formToken(next));}};
 const prior=session.messages.filter(m=>m.role==='assistant');
 useEffect(()=>{if(displayMessage?.id){const frame=requestAnimationFrame(()=>document.getElementById(pendingInfo?'purchase-confirmation':'consultation-result')?.scrollIntoView({block:'start',behavior:'smooth'}));return()=>cancelAnimationFrame(frame)}},[displayMessage?.id,pendingInfo]);
 useEffect(()=>{if(planEditing){const frame=requestAnimationFrame(()=>document.getElementById('purchase-confirmation')?.scrollIntoView({block:'center',behavior:'smooth'}));return()=>cancelAnimationFrame(frame)}},[planEditing]);
 function submit(text){setManualEdit('');setAck('');if(session.retry_request?.text===text){retry();return}ask(text,{useGuideYear:true})}
 const focusQuestion=()=>{document.getElementById('ev-question')?.scrollIntoView({block:'center',behavior:'smooth'});document.getElementById('ev-question')?.focus()};
 const focusForm=()=>document.getElementById('purchase-confirmation')?.scrollIntoView({block:'start',behavior:'smooth'});
 const fillTask=q=>{updateQuestion(q);requestAnimationFrame(focusQuestion)};
 const verifyFacts=e=>{e.preventDefault();if(ack===formKey){setAck('');setManualEdit('');if(pendingYear&&facts.purchase_date)ask(pendingInfo.input.question,{confirmedDate:true});else ask('按确认条件重新测算')}};
 return <div className="ev-workspace">
 <header className="ev-header"><div><div className="ev-kicker">济南 · 消费品以旧换新</div><h1>你想办理什么？</h1><p>查条件、办事流程或历史补贴。现在能否办理、实际资格仍需官方确认。</p></div><div className="ev-header-actions"><button type="button" className="ev-secondary" onClick={()=>{setAck('');setManualEdit('');newChat()}}>＋ 新建咨询</button><button type="button" className="ev-secondary" onClick={()=>document.getElementById('consultation-history')?.scrollIntoView({block:'start',behavior:'smooth'})}>我的咨询</button></div></header>
 <section className="ev-query ev-card">
 <div className="ev-query-intro"><span className="ev-kicker">政策咨询</span><span className="ev-scope-pill">2025/2026 历史 · 2027 济南待核实</span></div>
 <form aria-busy={busy} onSubmit={e=>{e.preventDefault();submit(question)}}>
  <label htmlFor="ev-question">你想咨询的问题</label>
  <textarea id="ev-question" aria-describedby="ev-question-help" value={question} disabled={busy} onChange={e=>updateQuestion(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();if(question.trim()&&!busy)submit(question)}}} placeholder="例如：济南现在能领冰箱补贴吗？或2025年手机怎么领？" rows={3} maxLength={2048}/>
  <p id="ev-question-help" className="ev-input-help">可以直接提问，不必先填表。需要测算时才确认真实购买信息。</p>
  <div className="ev-submit-row"><div className="ev-guide-year"><label htmlFor="ev-policy-year">咨询政策年份</label><select id="ev-policy-year" value={session.guide_year||'unknown'} disabled={busy} onChange={e=>setGuideYear(e.target.value)}><option value="unknown">尚未确定／问题中说明</option><option value="2025">2025 年（历史归档）</option><option value="2026">2026 年（历史政策）</option><option value="2027">2027 年（现行尚未核实）</option></select></div><button className="ev-primary" disabled={busy||!question.trim()}>{busy?'正在查找相关规定…':'开始咨询'}</button></div>
 </form>
 <p className="ev-year-note">选择的是咨询年份（选填），不是实际购买日期；同一商品估算以你确认的实际购买日为准。</p>
 {busy&&<div className="ev-wait" role="status"><span>正在接收本轮答复；请勿重复提交。</span><button className="ev-secondary" onClick={cancelWait}>停止等待</button></div>}
 <div className="ev-example-label">常见办理任务 <span>点选填入问题，可修改后再提交</span></div><div className="ev-examples">{QUICK.map(x=><button type="button" key={x.label} disabled={busy} onClick={()=>fillTask(x.q)}>{x.label}</button>)}</div>
 <details className="ev-first-guide" aria-label="首次咨询操作指引"><summary>如何咨询？</summary><ol aria-label="咨询步骤"><li><strong>1 选择年份，提出问题</strong><span>可直接输入问题，年份可选。</span></li><li><strong>2 只补必要信息</strong><span>需要估算时才确认实际购买日期、商品等。</span></li><li><strong>3 查看办理下一步</strong><span>看历史结论、需核实事项和来源。</span></li></ol><p>本轮咨询年份选择在答复完成后清空。若查其他年份，请明确写出；历史规定不证明现在能办理。</p></details>
 <AssistanceStatus health={health} onRefresh={refreshHealth}/>
 {health?.mode==='online_evaluation'&&<p className="ev-privacy-note">本试验仅对已登记的合成问题使用在线模型；其他问题在本机处理。请勿输入身份证、电话或账户等个人信息。</p>}
 </section>
 {err&&<div role="alert" className="ev-error"><p>{err}</p>{session.retry_request&&!busy&&<div className="ev-recovery"><button className="ev-primary" onClick={retry}>重试本轮咨询</button><button className="ev-secondary" onClick={focusQuestion}>修改问题</button></div>}{session.error&&<p>本轮未收到可核验答复，不使用旧结果判断金额或资格。</p>}</div>}
 <div className="ev-grid"><main>{data?<><section className="ev-card"><h3>{viewingHistory?'已保存的历史答复（不是本轮结果）':'本轮问题'}</h3><p>{displayMessage.input.question}</p></section><Result key={displayMessage.id} data={(activeAssist?.state==='online_verified'||activeAssist?.state==='mock_verified')?{...data,online_guidance:activeAssist}:data} saved={store.plans.some(p=>p.session_id===session.id&&p.evidence?.evidence?.audit_digest===data.evidence?.audit_digest)} onOpenSource={openSource} onSave={()=>save(displayMessage)} onSupplement={activeForm?focusForm:undefined} onContinue={focusQuestion} onEdit={displayMessage.id===latest?.id?()=>{setManualEdit(session.id);setAck('');requestAnimationFrame(focusForm)}:undefined}/>{health?.mode==='online_assisted'&&!viewingHistory&&<section className="ev-card ev-assist-card" aria-label="在线辅助咨询"><h3>在线辅助咨询（需确认）</h3><p>政策事实、日期、金额及资格仍由本地证据决定；辅助模型只能选择咨询目标和下一步。</p>
 <div className={'ev-assist-inline '+availability.tone}><span className={'ev-assist-dot '+availability.tone} aria-hidden="true"/>{availability.label}</div>
 {(!activeAssist||recovery?.canPreviewAgain)&&availability.canPreview&&<button type="button" className="ev-secondary" disabled={assistBusy} onClick={previewAssist}>{activeAssist?'重新创建本地预览':'预览本轮将发送的内容'}</button>}
 {!availability.canPreview&&!activeAssist&&<p>{availability.detail}</p>}
 {activeAssist?.state==='preview'&&<div aria-label="本轮发送预览" className="ev-assist-preview"><h4>确认之前，请核对本轮信息</h4><div className="ev-assist-preview-meta"><div><span>发送目的地</span><strong>{activeAssist.endpoint}</strong></div><div><span>单次最高预占</span><strong>{budgetLabel(activeAssist.max_reserved_micro_yuan)}</strong></div><div><span>独立预算上限</span><strong>{budgetLabel(activeAssist.budget_limit_micro_yuan)}</strong></div></div><p>实际传输的问题词：<strong>{activeAssist.preview_text}</strong></p><p>{activeAssist.note}</p><details><summary>查看完整请求内容</summary><pre>{JSON.stringify(activeAssist.payload_preview,null,2)}</pre></details><div className="ev-assist-buttons"><button type="button" className="ev-primary" disabled={assistBusy||!availability.canPreview} onClick={confirmAssist}>确认发送以上内容</button><button type="button" className="ev-secondary" disabled={assistBusy} onClick={cancelAssist}>撤回，不发送</button></div></div>}
 {recovery&&<div role="status" className="ev-assist-recovery"><strong>{recovery.title}</strong><p>{recovery.detail}</p></div>}
 {(activeAssist?.state==='online_verified'||activeAssist?.state==='mock_verified')&&<div role="status" className="ev-assist-recovery ok"><strong>{activeAssist.state==='mock_verified'?'本机合成建议已返回（仅验证流程）':'在线辅助建议已返回'}</strong><p>仅供查询方向参考，不新增政策事实或个人资格确认。</p></div>}
 </section>}</>:!activeForm&&<section className="ev-card ev-empty"><h2>办理前先核对三件事</h2><p>商品是否在范围、对应哪一年度、实际购买或申领情况。信息尚不清楚时，可先直接咨询；当前资格不做推断。</p></section>}
  {activeForm&&<section className="ev-card" id="purchase-confirmation"><h3>{pendingYear?'请确认实际购买日期':'请确认购买信息'}</h3><p>{pendingYear?'填写真实购买日后会按对应年度重新查询。尚未购买时请直接继续咨询计划购买年份，系统不会推断申请资格。':editing?'修改你已经确认的购买信息，重新估算。':'核对你刚才提到的信息。不需要重复手打；你可以确认使用或修改，未知项暂时留空。'}</p>{completeCandidates&&!pendingYear&&<div className="mt-3 p-3 bg-slate-50 border border-slate-200 rounded-lg"><p>请核对从你刚才的问题中识别的四项信息：</p><p className="font-semibold !text-slate-800">{candidates.product_category} · {candidates.purchase_date} · {candidates.energy_level} · ¥{Number(candidates.purchase_amount).toLocaleString('zh-CN')}</p><button type="button" className="ev-primary mt-2" disabled={allCandidatesFilled} onClick={acceptAllCandidates}>{allCandidatesFilled?'已填入以上信息':'核对并使用以上信息'}</button></div>}
 <form className="ev-facts" onSubmit={verifyFacts}>{formFields.map(([k,l])=><div key={k}><label htmlFor={'confirm-field-'+k}>{l}</label>{k in candidates?<div className="flex flex-wrap items-center gap-2 mt-1"><span className="text-xs font-normal text-slate-500">你刚才提到：{candidates[k]}{String(facts[k])===candidates[k]?'（已确认使用）':'（尚未确认）'}</span>{String(facts[k])!==candidates[k]&&<button type="button" className="ev-secondary !mt-0" aria-label={`确认使用${l}`} onClick={()=>acceptCandidate(k)}>确认使用</button>}<button type="button" className="ev-secondary !mt-0" aria-label={`修改${l}`} onClick={()=>document.getElementById('confirm-field-'+k)?.focus()}>修改</button></div>:k==='purchase_date'&&<span className="block text-xs font-normal text-slate-500 mt-1">没有可确认的实际购买日期，请填写真实购买日；咨询、开票或预计购买日期不能代替。</span>}{k==='energy_level'?<select id={'confirm-field-'+k} aria-label="能效等级" value={facts[k]} onChange={e=>editField(k,e.target.value)}><option value="">请选择</option>{['1级能效','2级能效','1级水效','无能效'].map(x=><option key={x}>{x}</option>)}</select>:<input id={'confirm-field-'+k} aria-label={l} type={k==='purchase_date'?'date':k==='purchase_amount'?'number':'text'} min={k==='purchase_amount'?'0.01':undefined} step={k==='purchase_amount'?'0.01':undefined} value={facts[k]} onChange={e=>editField(k,e.target.value)} placeholder={k==='product_category'?'例如：电冰箱':undefined}/>}</div>)}
  <label className="flex items-start gap-2"><input aria-label="我确认填写的是实际购买信息" type="checkbox" checked={ack===formKey} onChange={e=>setAck(e.target.checked?formKey:'')} style={{width:'auto',marginTop:3}}/><span>我确认填写的是实际购买信息，未知项可以留空。</span></label><button type="submit" className="ev-primary" disabled={ack!==formKey||(pendingYear?!facts.purchase_date:!Object.values(facts).some(x=>String(x).trim()))}>{pendingYear?'按购买日期继续查询':editing?'按修改后的信息重新估算':'提交已确认的信息'}</button></form></section>}</main>
 <aside id="consultation-history" className="ev-aside"><section className="ev-card"><h3>我的咨询</h3>{store.sessions.every(s=>!s.messages.length)?<p>完成一次咨询后，可以在这里继续查看记录。</p>:store.sessions.map(s=><div key={s.id} className="flex items-start gap-2"><button className="ev-history" aria-current={s.id===store.activeId?'true':undefined} onClick={()=>{setAck('');setManualEdit('');selectSession(s.id)}}><strong>{s.title}{s.id===store.activeId?'（当前）':''}</strong><span>{s.messages.length} 条消息</span></button><button className="ev-secondary shrink-0 whitespace-nowrap" aria-label={`删除会话 ${s.title}`} onClick={()=>deleteSession(s.id)}>删除</button></div>)}</section>
 {prior.length>0&&<section className="ev-card"><h3>本次咨询记录</h3>{prior.slice().reverse().map(m=><button key={m.id} className="ev-history" disabled={busy||!!session.retry_request} onClick={()=>selectEvidence(m)}><strong>{citizenAnswer(m.data).title}</strong><span>{m.input.question}</span></button>)}</section>}</aside></div></div>
}
