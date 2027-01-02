// Plain user-facing interpretation of the deterministic route metadata; no policy arithmetic or inference.
const LABELS={year_confirmation_required:'需确认实际购买年份',historical_2025:'2025年历史版本',historical_pause:'2025历史活动暂停与旧券边界',national_context:'2027国家层面已核，地方待核',historical_2026:'2026年历史版本',historical_comparison:'2025与2026历史版本对照',partial_comparison:'只能核对部分年份',boundary_conflict:'价格边界待官方核实',year_conflict:'适用年份或问题维度待确认',current_unknown:'当前新申请未核实',source_unavailable:'来源不足，暂不确认',unsupported_year:'该年度未核验',unverified:'暂未核验'};
const safeYear=y=>Number.isInteger(y)&&y>=2000&&y<=2099;
export function versionAuditView(a){
 if(!a||typeof a!=='object'||a.schema!=='policy-version-provenance/v1'||!Object.prototype.hasOwnProperty.call(LABELS,a.state)||!Array.isArray(a.requested_years)||!Array.isArray(a.sources)||!Array.isArray(a.boundaries)||!Array.isArray(a.conflicts))return null;
 const requested=a.requested_years.filter(safeYear);const groups=new Map();
 for(const s of a.sources){if(!s||!safeYear(s.year)||typeof s.reference!=='string'||typeof s.source_id!=='string'||!['historical_context','comparison_basis','historical_basis','national_context'].includes(s.role))continue;const key=`${s.year}:${s.role}`;const g=groups.get(key)||{year:s.year,role:s.role,references:[]};if(!g.references.includes(s.reference))g.references.push(s.reference);groups.set(key,g)}
 const sourceLines=[...groups.values()].map(g=>`${g.year}年${g.role==='national_context'?'国家层面（不是济南或个人资格依据）':g.role==='historical_context'?'旧活动背景（不是当前资格依据）':g.role==='comparison_basis'?'历史对照依据':'历史来源'}：${g.references.join('、')}`);
 const boundaryLines=a.boundaries.flatMap(x=>x&&typeof x.label==='string'&&(x.date===undefined||typeof x.date==='string')?[`${x.label}${x.date?'：'+x.date:''}${typeof x.note==='string'?'。'+x.note:''}`]:[]).slice(0,4);
 const conflicts=a.conflicts.flatMap(x=>x&&typeof x.note==='string'?[x.note]:[]).slice(0,2);
 const missing=Array.isArray(a.comparison?.missing_years)?a.comparison.missing_years.filter(safeYear):[];
 return {label:LABELS[a.state],requested:requested.length?requested.map(x=>`${x}年`).join('、'):'尚未确认',sourceLines,boundaryLines,conflicts,missing:missing.length?`${missing.join('、')}年缺少本项可核验资料，不用另一年替代。`:null};
}
