import {verifiedActions} from './citizenActionGuidance.mjs';
import {officialActions} from './officialActionGuidance.mjs';

const LABELS={product_category:'产品品类',purchase_date:'实际购买日期',energy_level:'能效等级',purchase_amount:'优惠后成交价'};
const ACTION_CLAUSES=new Set(['A4','A5','A6','A7F','D4','D5','D6F','D6A']);
// Conditional historical action only for the exactly reviewed official pause
// summary, not a live voucher or personal eligibility check.
const P25_RAW='477efc0aa24d40912d309c0cfeb0ff47dfa025995afa348f406a31738ed35140';
const P25_EXCERPT_SHA='046753d1229c357548360be699c6361ae7146c4e1c24b47b03c470c36af90b1a';
const P25_EXCERPT='公告明确：济南2025年度家电以旧换新和手机、平板、智能手表（手环）购新活动自2025年12月3日24时暂停。\n暂停前已领的资格仅能在原有效期内到参与商家核销；不能自动确认旧券有效、后续活动恢复或个人资格。';
const pauseActions=s=>s?.id==='P25-PAUSE'&&s.source_sha256===P25_RAW&&s.excerpt_sha256===P25_EXCERPT_SHA&&s.source_url==='https://jnbusiness.jinan.gov.cn/col8672/art/2025/art_8672_4785334.html'&&s.excerpt===P25_EXCERPT?['仅在暂停前已实际领取资格、且该资格仍在原有效期时，按原资格有效期到参与商家核销；先核实原券与交易记录。']:[];

export function citizenActionChecklist(data){
 const versioned=data?.selection?.kind==='versioned_policy';
 const versionState=data?.selection?.version_audit?.state;
 const auditSources=data?.selection?.version_audit?.sources;
 const roles=new Map((Array.isArray(auditSources)?auditSources:[]).filter(s=>s&&typeof s==='object').map(s=>[s.source_id,s.role]));
 const verified=(Array.isArray(data?.sources)?data.sources:[]).flatMap(source=>{
  if(!source||typeof source!=='object')return [];
  if(roles.get(source.id)==='historical_context'||['current_unknown','year_confirmation_required','year_conflict','unsupported_year','source_unavailable'].includes(versionState))return [];
  const exactOld=ACTION_CLAUSES.has(source?.id)||versioned&&/^[AD]/.test(source?.id||'');
  const text=exactOld?verifiedActions(source):source?.id==='P25-PAUSE'?pauseActions(source):versioned?officialActions(source):[];
  return (text||[]).map(line=>({text:versioned&&/^V26-/.test(source.id)?'2026年历史：'+line:versioned&&/^[AD]/.test(source.id)?'2025年历史：'+line:line,source_id:source.id}));
 }).slice(0,6);
 const missing=(Array.isArray(data?.required_facts)?data.required_facts:[])
  .filter(field=>field in LABELS).map(field=>LABELS[field]);
 const official=(Array.isArray(data?.eligibility?.required_checks)?data.eligibility.required_checks:[])
  .filter(x=>typeof x==='string'&&x.trim()).slice(0,4);
 return {verified,missing,official};
}
