import {citizenActionChecklist} from './citizenActionChecklist.mjs';
import {ARCHIVE_ACTIONS,verifiedActions} from './citizenActionGuidance.mjs';
import {officialActions} from './officialActionGuidance.mjs';
import {sourceDescriptor} from './policyLibrary.mjs';

const checks=new Set(['官方产品目录及参与商户','个人资格与活动剩余名额','购买凭证、最终成交价与官方办理期限','实际个人资格','实际资金余额','具体商品目录及交易状态','现行政策','是否于2025年12月3日24时前实际领取资格','原资格有效期及核销记录','后续官方调整及实际订单状态','实际个人资格及资金','济南地方实施细则与开始时间','具体商品品类及办理入口','个人资格与资金余额','国家通知及后续官方解释']);
const fields=new Set(['product_category','purchase_date','energy_level','purchase_amount']);
const ids=new Set([...Object.keys(ARCHIVE_ACTIONS),'P25-PAUSE','V26-SCOPE','V26-CLAIM','V26-INVOICE','V26-DEADLINE','V26-DELIVERY','V26-END-SCOPE','N27-NOTICE','N27-ATTACHMENT']);

// Build exclusively from existing fixed, reviewed action points and known public
// descriptors. Do not serialize the response, user facts, session, or model output.
export function buildChecklistExport(data){
 const sources=(Array.isArray(data?.sources)?data.sources:[]).filter(s=>s&&ids.has(s.id)&&sourceDescriptor(s).year);
 const list=citizenActionChecklist({sources,selection:data?.selection,required_facts:(Array.isArray(data?.required_facts)?data.required_facts:[]).filter(x=>fields.has(x)),eligibility:{required_checks:(Array.isArray(data?.eligibility?.required_checks)?data.eligibility.required_checks:[]).filter(x=>checks.has(x))}});
 const used=new Set(list.verified.map(x=>x.source_id));
 const references=[];
 for(const s of sources){
  const d=sourceDescriptor(s);
  if(!d.year||references.some(x=>x.id===s.id))continue;
  if(s.id==='P25-PAUSE'? !used.has(s.id) : d.link ? !officialActions(s).length : !verifiedActions(s)?.length)continue;
  references.push({id:s.id,label:d.label,link:d.link});
 }
 const lines=['问政济南 · 办理核对清单','仅供办理前核对；不是申请凭证、资格确认或金额承诺。2027年济南地方实施及个人资格尚未核实。历史资料和国家通知不代表当前地方可办。','','已核对的办理要点（注意适用年份和层级）',...((list.verified.length?list.verified.map(x=>'• '+x.text+'（依据 '+x.source_id+'）'):['• 目前没有可从已核来源确认的办理动作。'])), '', '还缺的材料或信息',...(list.missing.length?list.missing.map(x=>'• '+x):['• 暂无必填字段提示；不代表材料已经齐全。']),'','向官方确认',...(list.official.length?list.official.map(x=>'• '+x):['• 办理前向主管部门确认现行政策及个人资格。']),'','已核对来源',...(references.length?references.flatMap(x=>['• '+x.id+' · '+x.label,...(x.link?[x.link]:[])]):['• 暂无可导出的已核对来源。'])];
 return lines.join('\r\n')+'\r\n';
}
