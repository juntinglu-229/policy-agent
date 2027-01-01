// Local-only, versioned state. No provider configuration or credentials are accepted.
export const SESSION_KEY='wzj-session-store-v3';
export const FIELDS=['product_category','purchase_date','energy_level','purchase_amount'];
export const EMPTY=Object.fromEntries(FIELDS.map(k=>[k,'']));
const MAX_SESSIONS=20, MAX_MESSAGES=40, MAX_PLANS=40, MAX_STORAGE=1800000;
const id=()=>globalThis.crypto.randomUUID();
const isObject=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const secret=/\b(?:sk-[A-Za-z0-9_.-]{15,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16})\b/i;
const cleanText=t=>typeof t==='string'&&!secret.test(t)?t.slice(0,16000):'';
function safeTree(value,depth=0){
  if(depth>14)return null;
  if(typeof value==='string')return cleanText(value);
  if(value===null||typeof value==='boolean'||typeof value==='number'&&Number.isFinite(value))return value;
  if(Array.isArray(value))return value.slice(0,100).map(x=>safeTree(x,depth+1));
  if(!isObject(value))return null;
  return Object.fromEntries(Object.entries(value).filter(([k])=>!/(?:api[_-]?key|authorization|credential|password|secret|access[_-]?token)/i.test(k)&&!['__proto__','constructor','prototype'].includes(k)).slice(0,100).map(([k,v])=>[k,safeTree(v,depth+1)]));
}
function facts(v){return Object.fromEntries(FIELDS.flatMap(k=>{const x=v?.[k];return typeof x==='string'&&cleanText(x).trim()?[ [k,x.trim()] ]:k==='purchase_amount'&&typeof x==='number'&&Number.isFinite(x)&&x>0?[[k,x]]:[];}));}
const nonemptyText=x=>typeof x==='string'&&x.trim()!==''&&!secret.test(x);
const validFacts=v=>isObject(v)&&Object.keys(v).every(k=>FIELDS.includes(k))&&Object.entries(v).every(([k,x])=>k==='purchase_amount'?(typeof x==='number'&&Number.isFinite(x)&&x>0||typeof x==='string'&&Number.isFinite(Number(x))&&Number(x)>0):nonemptyText(x));
const validSource=s=>isObject(s)&&nonemptyText(s.id||s.source_id)&&nonemptyText(s.reference)&&nonemptyText(s.title)&&nonemptyText(s.clause)&&nonemptyText(s.excerpt)&&Number.isInteger(s.page)&&s.page>0&&nonemptyText(s.source_sha256);
const validSources=v=>Array.isArray(v)&&v.every(validSource);
const validPresentation=v=>isObject(v)&&['kind','title','body','next'].every(k=>typeof v[k]==='string'&&!secret.test(v[k]));
const validFormula=v=>v===null||isObject(v)&&['input_price','nominal_rate','cap'].every(k=>typeof v[k]==='number'&&Number.isFinite(v[k]));
// Exact fields consumed by the original evidence cards. Reject corrupt nested
// values before saving/restoring/rendering, rather than relying on optional chaining.
const stringArray=v=>Array.isArray(v)&&v.every(x=>typeof x==='string');
const validOperations=v=>Array.isArray(v)&&v.every(x=>isObject(x)&&['operation','status','detail'].every(k=>typeof x[k]==='string'));
const validEligibility=v=>isObject(v)&&v.state==='unknown'&&typeof v.label==='string'&&stringArray(v.required_checks);
const validValidity=v=>isObject(v)&&v.current_policy_verified===false&&['note','reviewed_archive_from','snapshot_period_end','schema_version','snapshot_status'].every(k=>typeof v[k]==='string')&&(v.snapshot_sha256===null||typeof v.snapshot_sha256==='string');
const validOriginalCardFields=v=>isObject(v)&&validOperations(v.operations)&&validEligibility(v.eligibility)&&stringArray(v.limitations)&&validValidity(v.validity);
function validData(v){return isObject(v)&&validOriginalCardFields(v)&&nonemptyText(v.status)&&['estimate','documents'].includes(v.intent)&&validPresentation(v.presentation)&&validSources(v.sources)&&validFacts(v.confirmed_facts)&&validFacts(v.candidate_facts)&&Array.isArray(v.required_facts)&&v.required_facts.every(k=>FIELDS.includes(k))&&validFormula(v.formula)&&(v.status==='historical_estimate'?(typeof v.historical_amount==='number'&&Number.isFinite(v.historical_amount)&&v.historical_amount>0&&v.formula!==null):v.historical_amount===null)&&isObject(v.evidence)&&validOriginalCardFields(v.evidence)&&nonemptyText(v.evidence.audit_digest)&&validSources(v.evidence.sources);}
function message(m){if(!isObject(m)||!nonemptyText(m.id))return null;if(m.role==='user')return typeof m.text==='string'?{id:m.id,role:'user',text:cleanText(m.text)}:null;
  if(m.role!=='assistant'||!Array.isArray(m.answer)||m.answer.length!==4||!m.answer.every(x=>typeof x==='string')||!validData(m.data)||!isObject(m.input)||typeof m.input.question!=='string'||!validFacts(m.input.facts))return null;
  if(!m.answer.every((x,i)=>x===[m.data.presentation.kind,m.data.presentation.title,m.data.presentation.body,m.data.presentation.next][i]))return null;
  return {id:m.id,role:'assistant',input:{question:cleanText(m.input.question),facts:facts(m.input.facts)},data:safeTree(m.data),answer:m.answer.map(cleanText)};
}

const GUIDE_YEARS=['unknown','2025','2026','2027'];
const validGuide=v=>GUIDE_YEARS.includes(v)?v:'unknown';
const validPositiveAmount=x=>(typeof x==='string'&&x.trim()!==''||typeof x==='number')&&Number.isFinite(Number(x))&&Number(x)>0;
const sameConfirmedFact=(k,a,b)=>k==='purchase_amount'?validPositiveAmount(a)&&validPositiveAmount(b)&&Number(a)===Number(b):String(a)===String(b);
const retryDraft=(v,messages,confirmed)=>{
 if(!isObject(v)||!nonemptyText(v.text)||!isObject(v.request)||!nonemptyText(v.request.question)||!['estimate','documents'].includes(v.request.mode)||!validFacts(v.request.facts)||messages.at(-1)?.role!=='user'||messages.at(-1).text!==v.text||!Object.entries(v.request.facts).every(([k,x])=>sameConfirmedFact(k,confirmed?.[k],x)))return null;
 return {text:cleanText(v.text),request:{question:cleanText(v.request.question),mode:v.request.mode,facts:facts(v.request.facts)}};
};
const INTERRUPTED='上次咨询未完成，已保留问题和条件。请重试本轮咨询，或修改问题后重新开始。';
const blank=(makeId=id)=>({id:makeId(),title:'新建咨询',messages:[],evidence:null,confirmed_facts:{},candidate_facts:{},current_object:null,current_policy_year:null,guide_year:'unknown',question:'',pending:null,retry_request:null,error:''});
export function freshState(makeId=id){const session=blank(makeId);return {version:3,activeId:session.id,sessions:[session],plans:[],storageWarning:''};}
function restoreSession(v){if(!isObject(v)||!nonemptyText(v.id)||!Array.isArray(v.messages))return null;
  const validated=v.messages.map(message),messages=validated.filter(Boolean).slice(-MAX_MESSAGES);
  const requestedEvidence=v.evidence===null?null:message(v.evidence);
  const evidence=requestedEvidence&&messages.find(m=>m.role==='assistant'&&m.id===requestedEvidence.id&&m.data.evidence.audit_digest===requestedEvidence.data.evidence.audit_digest);
  const bad=v.retry_request!=null&&!retryDraft(v.retry_request,messages,v.confirmed_facts)||validated.some(x=>!x)||v.evidence!==null&&!evidence||!validFacts(v.confirmed_facts)||!validFacts(v.candidate_facts)||!(v.current_object===null||typeof v.current_object==='string');
  const retry=bad?null:retryDraft(v.retry_request,messages,v.confirmed_facts);
  return {id:v.id,title:cleanText(v.title)||'咨询记录',messages,evidence:bad||retry?null:evidence||null,confirmed_facts:bad?{}:facts(v.confirmed_facts),candidate_facts:bad?{}:facts(v.candidate_facts),current_object:bad?null:typeof v.current_object==='string'?cleanText(v.current_object):null,current_policy_year:bad?null:[2025,2026,2027,'pending'].includes(v.current_policy_year)?v.current_policy_year:null,guide_year:validGuide(v.guide_year),question:retry?.text||cleanText(v.question),pending:null,retry_request:retry,error:retry?INTERRUPTED:'',restoredInvalid:bad};
}
function restorePlan(v,sessionIds){if(!isObject(v)||!nonemptyText(v.id)||!sessionIds.has(v.session_id)||!validData(v.evidence)||v.evidence.status!=='historical_estimate'||!validFacts(v.facts)||!FIELDS.every(k=>k in v.facts)||typeof v.amount!=='number'||!Number.isFinite(v.amount)||v.amount<=0||v.amount!==v.evidence.historical_amount)return null;
  return {id:v.id,session_id:v.session_id,question:cleanText(v.question),facts:facts(v.facts),amount:v.amount,evidence:safeTree(v.evidence)};
}
export function loadState(storage,makeId=id){try{const raw=storage?.getItem(SESSION_KEY);if(!raw)return freshState(makeId);if(raw.length>MAX_STORAGE)throw Error('capacity');const v=JSON.parse(raw);if(v.version!==3||!Array.isArray(v.sessions)||!Array.isArray(v.plans))throw Error('schema');const seen=new Set();const sessions=v.sessions.map(restoreSession).filter(s=>s&&!seen.has(s.id)&&seen.add(s.id)).slice(0,MAX_SESSIONS);if(!sessions.length)throw Error('empty');const activeId=sessions.some(s=>s.id===v.activeId)?v.activeId:sessions[0].id;const validOwners=new Set(sessions.filter(x=>!x.restoredInvalid).map(s=>s.id));const plans=v.plans.map(x=>restorePlan(x,validOwners)).filter(Boolean).slice(0,MAX_PLANS);const bad=sessions.length!==v.sessions.length||sessions.some(s=>s.restoredInvalid)||plans.length!==v.plans.length;return {version:3,activeId,sessions:sessions.map(({restoredInvalid,...s})=>s),plans,storageWarning:bad?'部分本地记录损坏，已安全忽略并请重新确认事实。':''};}catch{const s=freshState(makeId);return {...s,storageWarning:'本地记录无法读取，已安全启动新会话。'};}}

export function persistState(storage,state){try{if(!storage)throw Error("storage unavailable");const clean={version:3,activeId:state.activeId,sessions:state.sessions.map(restoreSession).filter(Boolean),plans:state.plans.map(x=>restorePlan(x,new Set(state.sessions.map(s=>s.id)))).filter(Boolean)};const raw=JSON.stringify(clean);if(raw.length>MAX_STORAGE)throw Error('capacity');storage?.setItem(SESSION_KEY,raw);return true;}catch{return false;}}
export const activeSession=s=>s.sessions.find(x=>x.id===s.activeId)||s.sessions[0];
function update(state,sessionId,fn){return {...state,sessions:state.sessions.map(s=>s.id===sessionId?fn(s):s)};}
export function createSession(state,makeId=id){const session=blank(makeId);const kept=[session,...state.sessions].slice(0,MAX_SESSIONS);return {...state,activeId:session.id,sessions:kept,plans:state.plans.filter(p=>kept.some(s=>s.id===p.session_id))};}
export function switchSession(state,sessionId){return state.sessions.some(s=>s.id===sessionId)?{...state,activeId:sessionId}:state;}
export function deleteSession(state,sessionId,makeId=id){const sessions=state.sessions.filter(s=>s.id!==sessionId);if(!sessions.length)return freshState(makeId);return {...state,sessions,activeId:state.activeId===sessionId?sessions[0].id:state.activeId,plans:state.plans.filter(p=>p.session_id!==sessionId)};}
export function setQuestion(state,sessionId,question){return update(state,sessionId,s=>s.pending?s:{...s,question,retry_request:question!==s.question?null:s.retry_request,error:question!==s.question?'':s.error});}
export function setGuideYear(state,sessionId,year){return update(state,sessionId,s=>s.pending?s:{...s,guide_year:validGuide(year),retry_request:validGuide(year)!==s.guide_year?null:s.retry_request,error:validGuide(year)!==s.guide_year?'':s.error});}
export function setError(state,sessionId,error){return update(state,sessionId,s=>({...s,error}));}
const OBJECTS=[['平板电脑','平板电脑|平板计算机'],['手机','手机'],['平板','平板'],['智能手表','智能手表|手表|手环'],['电冰箱','冰箱|冰柜|冷柜'],['洗衣机','洗衣机'],['电视机','电视'],['空调','空调'],['热水器','热水器'],['电脑','电脑|笔记本'],['家用灶具','灶具|燃气灶'],['吸油烟机','油烟机'],['净水器','净水器'],['洗碗机','洗碗机'],['微波炉','微波炉'],['电饭煲','电饭煲|电饭锅'],['数码','数码'],['家电','家电|电器']];
function objectOf(text){let work=text.split(/(?:不是|不买)[^，,。]+[，,](?:是|换成|改成)/).at(-1);const hits=[];for(const [name,pattern] of OBJECTS){const rx=new RegExp(pattern,'g');if(rx.test(work)){hits.push(name);work=work.replace(rx,'');}}const concrete=hits.filter(x=>!['家电','数码'].includes(x));return concrete.length===1?concrete[0]:concrete.length>1?null:hits.length===1?hits[0]:null;}
const replacement=/(?:换(?:成|为)?|改(?:成|为)?|另选|重新选)\s*(?:另(?:一)?|新|一?(?:台|件|个|部|套|只)(?:新|别的)?)/;
const addition=/(?:还|又|再|另外|另行|额外|新增|新)\s*(?:买|购|购买|购入|下单|添置)(?:了|过)?\s*(?:一|另|新|第[二三四五]|[2-9])?(?:台|件|个|部|套|只)?|第[二三四五2-9](?:台|件|个|部|套|只)/;
function newItem(text,named,current){return !!(named||current)&&(replacement.test(text)||addition.test(text)||/(?:另一|另一个|别的|不同的)(?:台|件|个|部|套|只)?(?:商品|产品|设备|家电|冰箱|空调|洗衣机|电视|手机|电脑|平板)/.test(text));}

const unknown=/(?:不明|未知|不详|不确定|不记得|记不清|忘记|忘了|尚?未(?:确定|填写|确认|提供)|没(?:填|记住)|不准确)/;
const fieldWords={purchase_date:/购买(?:的)?(?:日期|时间|日子)|购入日期|成交日期|买的日子/,purchase_amount:/成交价|购买金额|价格|实际金额|优惠后/,energy_level:/能效|水效|等级/,product_category:/商品品类|产品品类|型号|类别/};
function invalidated(text){const parts=text.split(/[，,。；;！？?\n]+/);return FIELDS.filter(k=>parts.some(c=>fieldWords[k].test(c)&&unknown.test(c)));}
export function editField(state,sessionId,key,value){if(!FIELDS.includes(key))return state;return update(state,sessionId,s=>{let confirmed={...s.confirmed_facts},candidate={...s.candidate_facts};if(key==='product_category'&&confirmed[key]!==value){confirmed={};candidate={};}if(value==='')delete confirmed[key];else confirmed[key]=value;delete candidate[key];return {...s,confirmed_facts:confirmed,candidate_facts:candidate,current_object:key==='product_category'?objectOf(value):s.current_object,evidence:null,retry_request:null,error:''};});}
function payloadFacts(confirmed){const out=facts(confirmed);if('purchase_amount'in out){const amount=Number(out.purchase_amount);if(Number.isFinite(amount)&&amount>0)out.purchase_amount=amount;else delete out.purchase_amount;}return out;}
const yearsInQuestion=text=>[...new Set([...text.matchAll(/(?<!\d)(20\d{2})(?=年|年度|[-/.]|\s|\s*政策|\s*补贴|\s*活动)/g)].map(m=>Number(m[1])))];
const isEstimateQuestion=text=>/算|估|补贴多少|多少钱|测算|金额|能领|可领/.test(text)&&!/对比|比较|区别|差异/.test(text);
export function prepareSubmission(state,sessionId,text,makeId=id,options={}){const session=state.sessions.find(s=>s.id===sessionId);if(!session||session.pending||!text.trim())return null;
 const originalText=text;
 // The explicit draft choice scopes a policy question, never confirms a purchase date.
 // Existing explicit dates/years, confirmed actual purchase date and internal re-estimates retain their original semantics.
 const guide=validGuide(session.guide_year);
 const explicitlyDated=yearsInQuestion(text).length>0;
 const confirmedPurchase=session.confirmed_facts.purchase_date;
 const hasConfirmedPurchase=/^20\d{2}-\d{2}-\d{2}$/.test(confirmedPurchase||'');
 const namedOriginal=objectOf(text);
 const sameItem=!!session.current_object&&(namedOriginal===session.current_object||!namedOriginal&&/^(?:那|那么|这个|它|刚才|上述|该(?:产品|商品)|具体|继续|补贴多少|能领多少|多少钱)/.test(text.trim()))&&!newItem(text,namedOriginal,session.current_object);
 const estimateAsk=isEstimateQuestion(text);
 if(options.useGuideYear===true&&guide!=='unknown'&&!options.confirmedDate&&!explicitlyDated&&hasConfirmedPurchase&&sameItem&&estimateAsk&&confirmedPurchase.slice(0,4)!==guide){
  const error=`选择的政策年份与这件商品已确认的实际购买日（${confirmedPurchase}）不同。按实际购买日估算请选“尚未确定”；若要查询另一年度政策，请在问题中明确写出该年份。本轮未提交，原购买信息仍保留。`;
  return {blocked:true,state:update(state,sessionId,s=>({...s,question:originalText,evidence:null,retry_request:null,error}))};
 }
 if(options.useGuideYear===true&&guide!=='unknown'&&!options.confirmedDate&&!explicitlyDated&&!/按修改后的条件重算|重新测算|按确认条件|按已确认/.test(text))text=`${guide}年：${text}`;
 const confirmedDate=options.confirmedDate===true&&/^20\d{2}-\d{2}-\d{2}$/.test(session.confirmed_facts.purchase_date||'')?session.confirmed_facts.purchase_date:null;
 const named=objectOf(text),bareFollowup=/^(?:那|那么|这个|它|刚才|上述|该(?:产品|商品)|具体|继续)/.test(text.trim())||/^(?:办理流程|申请流程|领取资格|补贴标准|补贴比例|上限|覆盖范围)(?:呢|是什么|是多少|怎么|如何)?[？?]?$/.test(text.trim())||/^(?:还要|还需要|需要|必须|怎么|如何|可以|能不能|如果|过期|退货)?(?:交旧|旧机|回收|发票|开票|票据|核销|激活|拆封|材料|证件|凭证|身份证|有效期|失效|过期|退货|门店|电商)(?:.{0,35})[？?]?$/.test(text.trim());
 const years=yearsInQuestion(text);
 const explicitYear=confirmedDate?Number(confirmedDate.slice(0,4)):years.length===1?years[0]:null;const yearTopic=/补贴|资格|申领|领取|用券|领券|核销|发票|开票|截止|签收|送货|配送|安装|资金|流程|办理|范围|标准|材料|能领|能补|多少钱|金额|测算|估算|能不能|还能申请/;
 const priorYear=session.current_policy_year??(session.confirmed_facts.purchase_date?Number(session.confirmed_facts.purchase_date.slice(0,4)):null);const objectChanged=!!named&&!!session.current_object&&named!==session.current_object||newItem(text,named,session.current_object);
 const pendingYear=(!years.length&&!!priorYear&&(yearTopic.test(text)||bareFollowup)&&(priorYear==='pending'||objectChanged))||(years.length>1&&years.some(y=>y===2026||y===2027));
 const yearFollowup=!years.length&&[2026,2027].includes(priorYear)&&!objectChanged&&!/就业|医保|医疗|住房|人才|税收|养老|生育/.test(text)&&(bareFollowup||yearTopic.test(text));
 const unrelated=!named&&!bareFollowup&&!yearFollowup&&!pendingYear&&!/按修改后的条件重算|重新测算|重算|按确认条件|按已确认/.test(text);
 const current_policy_year=[2025,2026,2027].includes(explicitYear)?explicitYear:pendingYear?'pending':!unrelated&&!objectChanged&&[2025,2026,2027].includes(priorYear)?priorYear:null;
 const switchItem=pendingYear||!!explicitYear&&priorYear!==null&&priorYear!==current_policy_year||newItem(text,named,session.current_object)||!!named&&!!session.current_object&&named!==session.current_object;
 let confirmed=confirmedDate?{purchase_date:confirmedDate}:switchItem||unrelated?{}:{...session.confirmed_facts},candidate=confirmedDate?{}:switchItem||unrelated?{}:{...session.candidate_facts};
 for(const k of invalidated(text)){delete confirmed[k];delete candidate[k];}
 const current_object=named||(unrelated?null:session.current_object);
 let question=(bareFollowup||yearFollowup)&&!named&&current_object?`${current_object}：${text}`:text;if(pendingYear&&!years.length&&!confirmedDate)question=`适用年份待确认：${question}`;else if(yearFollowup&&current_policy_year&&!confirmedDate)question=`${current_policy_year}年度：${question}`;
 const mode=isEstimateQuestion(text)?'estimate':'documents';
 const request={question,mode,facts:mode==='estimate'?payloadFacts(confirmed):confirmed.purchase_date?{purchase_date:confirmed.purchase_date}:{}};
 const token=makeId(),msg={id:makeId(),role:'user',text:originalText};
 const next=update(state,sessionId,s=>({...s,title:s.messages.length?s.title:cleanText(originalText).slice(0,24)||'咨询记录',messages:[...s.messages,msg].slice(-MAX_MESSAGES),confirmed_facts:confirmed,candidate_facts:candidate,current_object,current_policy_year,guide_year:guide,question:originalText,evidence:null,pending:token,retry_request:{text:originalText,request},error:''}));
 return {state:next,request,sessionId,token,text:originalText};
}
export function prepareRetry(state,sessionId,makeId=id){
 const session=state.sessions.find(s=>s.id===sessionId);if(!session||session.pending)return null;
 const retry=retryDraft(session.retry_request,session.messages,session.confirmed_facts);if(!retry)return null;
 const token=makeId(),next=update(state,sessionId,s=>({...s,pending:token,evidence:null,error:'',question:retry.text}));
 return {state:next,sessionId,token,...retry};
}
export function completeSubmission(state,submitted,data,makeId=id){return update(state,submitted.sessionId,s=>{if(s.pending!==submitted.token)return s;if(!validData(data))return {...s,pending:null,error:"本机答复结构无效，未保存，请重新尝试。",question:submitted.text,evidence:null};const view=data.presentation;const confirmed=data.selection?.kind==='versioned_policy'?(submitted.request.facts.purchase_date?{purchase_date:submitted.request.facts.purchase_date}:{}):{...s.confirmed_facts};if(data.intent==='estimate'){for(const k of FIELDS){if(!(k in (data.confirmed_facts||{}))||data.required_facts?.includes(k))delete confirmed[k];} }
 const item={id:makeId(),role:'assistant',input:{question:submitted.text,facts:submitted.request.facts},data,answer:[view.kind,view.title,view.body,view.next]};return {...s,messages:[...s.messages,item].slice(-MAX_MESSAGES),evidence:item,confirmed_facts:confirmed,candidate_facts:facts(data.candidate_facts),current_policy_year:data.selection?.decision==='year_missing'?'pending':s.current_policy_year,pending:null,retry_request:null,guide_year:'unknown',question:'',error:''};});}
export function failSubmission(state,submitted,error){return update(state,submitted.sessionId,s=>s.pending===submitted.token?{...s,pending:null,error,question:submitted.text,evidence:null}:s);}
export function savePlan(state,sessionId,message,makeId=id){if(!validData(message?.data)||message.data.status!=='historical_estimate'||!state.sessions.some(s=>s.id===sessionId&&s.messages.some(m=>m.id===message.id)))return state;if(state.plans.some(p=>p.session_id===sessionId&&p.evidence?.evidence?.audit_digest===message.data.evidence.audit_digest))return state;const plan={id:makeId(),session_id:sessionId,question:message.input.question,facts:facts(message.data.confirmed_facts||message.input.facts),amount:message.data.historical_amount,evidence:message.data};return {...state,plans:[plan,...state.plans].slice(0,MAX_PLANS)};}
export function openPlan(state,plan){if(!state.plans.some(p=>p.id===plan.id&&p.session_id===plan.session_id)||!restorePlan(plan,new Set(state.sessions.map(s=>s.id)))||state.sessions.some(s=>s.id===plan.session_id&&s.pending))return state;const next=switchSession(state,plan.session_id);return update(next,plan.session_id,s=>({...s,confirmed_facts:facts(plan.facts),candidate_facts:{},current_object:objectOf(plan.facts.product_category||''),current_policy_year:null,question:'请按修改后的条件重算',evidence:null,retry_request:null,error:''}));}

export function selectEvidence(state,sessionId,item){return update(state,sessionId,s=>!s.pending&&!s.retry_request&&s.messages.some(m=>m.id===item.id&&m.role==='assistant')?{...s,evidence:s.messages.find(m=>m.id===item.id&&m.role==='assistant')}:s);}
