import {verifiedActions} from './citizenActionGuidance.mjs';

const LABELS={product_category:'产品品类',purchase_date:'实际购买日期',energy_level:'能效等级',purchase_amount:'优惠后成交价'};
const ACTION_CLAUSES=new Set(['A4','A5','A6','A7F','D4','D5','D6F','D6A']);

export function citizenActionChecklist(data){
 const verified=(Array.isArray(data?.sources)?data.sources:[]).flatMap(source=>
  ((ACTION_CLAUSES.has(source?.id)?verifiedActions(source):null)||[]).map(text=>({text,source_id:source.id}))
 ).slice(0,6);
 const missing=(Array.isArray(data?.required_facts)?data.required_facts:[])
  .filter(field=>field in LABELS).map(field=>LABELS[field]);
 const official=(Array.isArray(data?.eligibility?.required_checks)?data.eligibility.required_checks:[])
  .filter(x=>typeof x==='string'&&x.trim()).slice(0,4);
 return {verified,missing,official};
}
