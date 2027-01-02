// Historical document library is not an eligibility consultation. Its own queries always name a reviewed year.
export const LIBRARY_QUERIES=[...['家电补贴范围','家电补贴标准','家电补贴办理流程','数码补贴范围','数码补贴标准','数码补贴办理流程','家电补贴资格如何核销','数码补贴资格如何核销','家电交旧回收要求','家电销售发票要求','数码销售发票要求','数码拆封激活要求'].map(q=>`2025年${q}`),...['家电数码补贴范围','家电补贴办理流程','家电活动什么时候截止','家电发票要求','家电送货安装期限'].map(q=>`2026年${q}`),'2025年12月4日家电补贴还有哪些资格可领？','2027年国家消费品以旧换新政策支持范围是什么？'];
const J26_RULE='https://jnbusiness.jinan.gov.cn/col/col25064/art/2026/art_9be60bca1df04988b862675b4f191917.html';
const J26_START='https://jnbusiness.jinan.gov.cn/col8672/art/2026/art_8672_4785683.html';
const J26_END='https://jnbusiness.jinan.gov.cn/col/col8672/art/2026/art_05db50a31e954cf4b87a05d3ca6a2084.html';
const OFFICIAL={
 'V26-SCOPE':['2026','official_html_summary',J26_RULE], 'V26-CLAIM':['2026','official_html_summary',J26_START],
 'V26-INVOICE':['2026','official_html_summary',J26_START], 'V26-DEADLINE':['2026','official_html_summary',J26_END],
 'V26-DELIVERY':['2026','official_html_summary',J26_RULE], 'V26-END-SCOPE':['2026','official_html_summary',J26_END],
 'P25-PAUSE':['2025','official_html_summary','https://jnbusiness.jinan.gov.cn/col8672/art/2025/art_8672_4785334.html'],
 'N27-NOTICE':['2027','official_html_summary','https://www.ndrc.gov.cn/xxgk/zcfb/tz/202612/t20261229_1410918.html'],
 'N27-ATTACHMENT':['2027','official_pdf_summary','https://www.ndrc.gov.cn/xxgk/zcfb/tz/202612/P020261229649544948749.pdf']
};
const archived=s=>/^[AD]\d+[A-Z]*$/.test(s?.id||'')&&!s?.source_format;
function knownOfficial(s){
 const entry=OFFICIAL[s?.id];if(!entry)return null;
 if(s.source_format!==entry[1]||s.source_url!==entry[2])return null;
 if(entry[0]!=='2026'&&String(s.policy_year)!==entry[0])return null;
 if(s.policy_year!=null&&String(s.policy_year)!==entry[0])return null;
 return entry;
}
export const sourceYear=s=>archived(s)?'2025':knownOfficial(s)?.[0]||null;
export function sourceMatches(s,year='all',category='all'){
 const y=sourceYear(s);if(!y||year!=='all'&&year!==y)return false;if(category==='all')return true;
 if(archived(s))return s.id.startsWith(category);
 if(y==='2027')return false; // National scope is not an inferred local product category.
 if(s.id==='P25-PAUSE')return category==='A'||category==='D';
 return category==='A'||category==='D'&&s.id!=='V26-DELIVERY';
}
const CURRENT=/现在|当前|今天|最新|今年|还能|新买|新购/;
const NATION=/国家|全国|发改委|发展改革委|财政部/;
const POLICY=/以旧换新|消费品|家电|数码|手机|智能|补贴|通知|附件|范围|标准/;
export function librarySearchPlan(text,year='all'){
 const q=String(text||'').trim();if(!q)return {queries:[],local:false,year:null,reason:null,term:''};
 const years=[...new Set([...q.matchAll(/(?<!\d)(20\d{2})(?=年|年度|[-/.]|\s|\s*政策|\s*补贴|\s*$)/g)].map(m=>m[1]))];
 const explicit=years.length===1?years[0]:null;
 const term=q.replace(/^(?:2025|2026|2027)(?:年度|年|\s*)/,'').trim();
 if(years.length>1)return {queries:[],local:false,year:null,reason:'multiple',term};
 if(CURRENT.test(q))return {queries:[],local:false,year:explicit,reason:'current_unverified',term};
 if(explicit==='2027')return NATION.test(q)&&POLICY.test(q)&&!q.includes('济南')?{queries:[q],local:true,year:'2027',reason:null,term}:{queries:[],local:false,year:'2027',reason:'local_2027_unverified',term};
 if(explicit)return ['2025','2026'].includes(explicit)?{queries:[q],local:true,year:explicit,reason:null,term}:{queries:[],local:false,year:null,reason:'year_unverified',term};
 if(year==='2027')return q.includes('济南')?{queries:[],local:false,year:'2027',reason:'local_2027_unverified',term}:{queries:[],local:true,year:'2027',reason:null,term};
 return {queries:(year==='all'?['2025','2026']:[year]).filter(y=>['2025','2026'].includes(y)).map(y=>`${y}年${q}`),local:true,year:null,reason:null,term};
}
export const librarySearchQueries=(text,year='all')=>librarySearchPlan(text,year).queries;
export function sourceLocation(s){
 if(knownOfficial(s)&&s.source_format==='official_html_summary')return `官方网页 · ${s.section||'已核对摘要'}`;
 if(knownOfficial(s)&&s.source_format==='official_pdf_summary')return `官方PDF附件 · ${s.section||'已核对摘要'}`;
 return archived(s)&&s?.page?`第${s.page}${s.page_end&&s.page_end!==s.page?'–'+s.page_end:''}页`:'原文位置未核实';
}
export const officialSourceHref=s=>knownOfficial(s)?.[2]||null;
export function formatSourceTime(value){
 if(typeof value!=='string'||!/^[0-9]{4}-[0-9]{2}-[0-9]{2}T.*(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value))return null;
 const date=new Date(value);if(!Number.isFinite(date.getTime()))return null;
 const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(date).map(p=>[p.type,p.value]));
 return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}（北京时间）`;
}
export function sourceDescriptor(s){
 const year=sourceYear(s);const link=officialSourceHref(s);const national=year==='2027';const pause=s?.id==='P25-PAUSE'&&year==='2025';
 const official=!!link;const pdf=official&&s.source_format==='official_pdf_summary';
 const label=national?'2027 国家政策 · 济南实施未核实':pause?'2025 济南暂停公告 · 历史边界':year==='2026'?'2026 济南历史政策':year==='2025'?'2025 济南历史归档':'来源身份未核实';
 const boundary=national?'只说明国家层面的支持方向，济南地方实施、办理入口、资金和个人资格仍须官方核实。':pause?'历史暂停公告仅说明原活动边界；暂停前取得的资格须在原有效期核销，不证明你仍有有效券。':year?'历史资料不能证明当前政策有效或个人资格。实际办理须向主管部门确认。':'来源身份、适用年份或官方链接未通过本地核对，不据此判断政策资格。';
 return {year,label,boundary,level:national?'国家层面':year?'济南地方':'未核实',kind:pdf?'官方PDF附件核对摘要（非全文）':official?'官方网页核对摘要（非全文）':archived(s)?'历史档案原文片段':'未核实来源',link,retrieved:official?s.retrieved_at||null:null,status:national?'地方待核实':pause?'历史暂停':year?'历史资料':'未核实',linkLabel:national?'查看国家发展改革委官方原文':'查看济南市商务局官方原文'};
}
