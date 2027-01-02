import {verifiedActions} from "./citizenActionGuidance.mjs";
// Citizen-facing presentation derived from the already selected, verified archive.
// No policy values or process facts are embedded here.
const FIELD_NAMES={product_category:'产品品类',purchase_date:'实际购买日期',energy_level:'能效等级',purchase_amount:'优惠后成交价'};
const clauseBody=s=>String(s?.excerpt||'').replace(/^第[一二三四五六七八九十]+条(?:补贴时间及范围|补贴范围|补贴标准|补贴资格领取)/,'');
function sentences(source){const text=clauseBody(source);return Array.from(text.matchAll(/[^。！？]+[。！？]/g),m=>m[0].trim()).filter(Boolean);}
function steps(source){const text=clauseBody(source);const parts=[
 text.match(/(?:个人消费者)?通过[^，。]+服务平台/)?.[0],
 text.match(/完成[^，。]+认证/)?.[0],
 text.match(/根据需求领取补贴资格(?:（[^）]+）)?/)?.[0],
 text.match(/补贴资格须在[^，。]+内使用/)?.[0],
 text.match(/未使用的自动失效[^。]*。/)?.[0],
 ];return parts.every(Boolean)?parts:sentences(source);}
const guidanceLines=(s,procedure=false)=>verifiedActions(s)??(s?.source_sha256?["这段原文尚未整理为已核对的办理指引，请查看下方政策依据并向官方确认。"]:procedure?steps(s):sentences(s));
const sourceLabel=s=>String(s?.id||'').startsWith('D')?'数码历史规定':'家电历史规定';
const officialSummary=s=>['official_html_summary','official_pdf_summary'].includes(s?.source_format);
const baseScope='仅依据已审阅的济南市 2025 年历史文件；当前政策、实际申领资格及名额尚未核实。';
export function citizenAnswer(data){
 const required=Array.isArray(data.required_facts)?data.required_facts:[];const rows=Array.isArray(data.sources)?data.sources:[];const kind=data.presentation?.kind;
 if(data.selection?.kind==='versioned_policy'){
  const v=data.presentation;const blocks=rows.map(s=>({id:s.id,label:officialSummary(s)?`${s.reference} · ${s.section}`:s.clause,lines:officialSummary(s)?s.excerpt.split('\n').filter(Boolean):guidanceLines(s),ordered:false}));
  const hasNational=rows.some(s=>s.id?.startsWith('N27-')),hasPause=rows.some(s=>s.id==='P25-PAUSE'),hasOld=rows.some(s=>/^[AD]/.test(s.id||'')),hasNew=rows.some(s=>s.id?.startsWith('V26-'));const scope=hasNational?'国家2027层面已核；济南地方实施、办理渠道与实际个人资格仍未核实。':hasPause?'仅核实2025历史暂停公告；旧资格有效性、后续恢复及实际个人资格待官方核实。':!rows.length?'本次没有可用于该问题的已核验来源；当前资格尚未核实。':hasOld&&hasNew?'两组来源分别属于2025与2026历史版本；不代表现行资格。':hasNew?'所引来源为2026年度历史活动；2027年新购买或当期资格尚未核实。':'所引来源为2025历史归档；当前资格尚未核实。';return {kind:required.length?'missing':v.kind==='unknown'?'unknown':'documents',title:v.title,lead:v.body,blocks,next:v.next,scope};
 }
 const q=String(data.question||'');const asksCurrent=/(?:当前|现在|目前|最新|今年|202[67]年)/.test(q)&&(!/(?:历史|2025年)/.test(q)||/(?:现在|当前|目前).{0,8}(?:能|可|是否|还)/.test(q));
 if(asksCurrent)return {kind:'unknown',title:'当前政策暂未核实',lead:'你问的是现在能否办理。本地只有2025年历史文件，不能据此判断当前规定或资格。',blocks:[],next:'请向官方确认当期有效文件、办理入口和个人资格；也可以查看已找到的历史依据。',scope:baseScope};
 if(required.length)return {kind:'missing',title:'还需要确认购买信息',lead:'现在还不能给出金额。请先确认真实购买信息，未知的项目可以暂时留空。',blocks:[],next:`请补充${required.map(k=>FIELD_NAMES[k]||k).join('、')}。`,scope:baseScope};
 if(data.status==='historical_estimate'&&typeof data.historical_amount==='number'&&data.formula){const amount=data.historical_amount.toLocaleString('zh-CN',{maximumFractionDigits:2});return {kind:'estimate',title:`历史规则测算：¥${amount}`,lead:'根据你本次确认的信息，已按当时的规则完成估算。不是实际可领取金额。',blocks:[],next:'如需保留这份历史估算，可以保存；实际办理前须核对当前政策和个人资格。',scope:baseScope};}
 if(kind==='partial'&&rows.length){return {kind:'partial',title:data.selection?.dimension==='materials'?'只找到部分历史材料要求':'具体参与门店名单尚未核实',lead:data.selection?.dimension==='materials'?'这些是现有历史文件明确写出的部分要求，并不是完整材料清单。':'仅核实到历史参与渠道要求，具体当期门店名称和地址未核实。',blocks:rows.map(s=>({id:s.id,label:s.clause,lines:guidanceLines(s),ordered:false})).filter(x=>x.lines.length),next:data.selection?.dimension==='materials'?'实际办理前请向官方确认完整材料、办理入口和当前资格。':'请向官方核对当期参与门店名单和实际资格。',scope:baseScope};}
 if(kind==='unknown'||!rows.length||data.selection?.complete===false){return {kind:'unknown',title:'暂时无法确认',lead:String(data.presentation?.body||data.summary||'').split(/\n\s*\n/)[0]||'没有足够的已核验依据，暂不作结论。',blocks:[],next:'可明确要查的商品与问题，或提供正式文件；如果你是要现在办理，请向官方核对当期政策。',scope:baseScope};}
 const related=data.selection?.kind==='related';const comparison=kind==='compare';const procedure=data.selection?.dimension==='procedure'||data.selection?.dimension==='qualification';
 const extendedTitle={redemption:'领取资格后怎样使用？',recycling:'历史回收旧家电的规定',invoice:'历史购新发票要求',activation:'历史数码激活要求'}[data.selection?.dimension];
 const blocks=rows.map(s=>({id:s.id,label:comparison?sourceLabel(s):extendedTitle?s.clause:procedure?'历史文件列明的办理顺序':data.selection?.dimension==='amount'?'历史补贴标准':data.selection?.dimension==='scope'?'历史覆盖范围':'相关历史条款',lines:guidanceLines(s,procedure),ordered:procedure})).filter(b=>b.lines.length);
 const title=related?'找到相关历史规定，具体问题仍需核对':comparison?'两类政策的历史规定对比':extendedTitle|| (procedure?'当时的办理要求是什么？':data.selection?.dimension==='amount'?'历史补贴怎么算？':data.selection?.dimension==='scope'?'历史补贴覆盖哪些商品？':'找到相关历史条款');
 return {kind:related?'related':comparison?'compare':procedure?'procedure':'documents',title,lead:related?'现有文件与问题有关，但不能确定足以回答你的具体情况。':data.selection?.dimension==='recycling'&&rows.some(s=>s.excerpt.includes('鼓励消费者'))?'这条历史文件用的是“鼓励”交售旧家电，并列明有交旧意愿时的预约方式；当期要求仍需核对。':procedure?'以下步骤仅来自当时文件，不代表今天的办理入口仍可使用。':comparison?'下面分别列出两份历史文件的同一维度。':'以下是当时文件中的相关规定。',blocks,next:extendedTitle?'请按所引历史条款核对；实际门店、资料、现行办理和个人资格须官方确认。':procedure?'如果准备实际办理，先向官方确认当前入口、资格和剩余名额。':related?'可继续说明商品类型及想核对的范围、标准或办理步骤。':data.selection?.dimension==='amount'?'若希望估算你自己的历史购买情况，可继续描述实际购买日期、品类、能效和成交价。':'请核对具体商品及当期有效的政策文件。',scope:baseScope};
}
