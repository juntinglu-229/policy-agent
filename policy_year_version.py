"""Explicit historical-year routing; verified local summaries of official public HTML, never current eligibility."""
from pathlib import Path
from datetime import date
import json,re,hmac
from policy_audit import digest_bytes,canonical_json,envelope_digest
from policy_boundary_supplement import load_supplement,SUPPLEMENT_SHA,historical_pause_request,NATIONAL_TOPIC,NATIONAL_SCOPE
REGISTRY=Path(__file__).resolve().parent/'rules'/'policy_web_2026.json'
REGISTRY_SHA='a0abfcce6bc78d3739a4aa6a5eea0156c6f29082264253864b452b9799adfb7a'
SCHEMA='policy-web-version-audit/v1'
DOMAIN=re.compile(r'家电|数码|智能(?:产品|眼镜|手表)|手机|平板|手环|冰箱|洗衣机|空调|电视|热水器|电脑|补贴|资格券|用券|领券|开票|发票|收货|签收|送货|安装|核销|活动截止')
OTHER=re.compile(r'汽车|医疗|医保|住房|人才|税收|失业|就业|生育|养老')
YEAR=re.compile(r'(?<!\d)(20\d{2})(?=年|年度|[-/.]|\s|\s*政策|\s*补贴|\s*活动|\s*与|\s*和|\s*、|\s*$)')
CURRENT=re.compile(r'现在|当前|目前|今天|今年|明年|最新|当下|还能|仍能|还可以|还能否|继续领|新买|准备买|打算买|计划买')
DELIVERY=re.compile(r'配送|送货|安装|签收|收货|履约')
PURCHASE27=re.compile(r'2027(?:年|[-/.])[^，。；？?]{0,22}(?:新购|新买|购买|买|下单|领券|申请|申领|核销|开票)')
DIGITAL=re.compile(r'数码|手机|平板|手环|手表|智能眼镜')
COMPARISON=re.compile(r'对比|比较|区别|差异|不同|变化|相比|比')
AMOUNT=re.compile(r'能领多少|能补多少|补贴多少|多少钱|补多少|测算|试算|计算|金额|比例|上限|标准')
CLOSING=re.compile(r'截止|最后|结束|逾期|过期|开票|发票|领券|用券|核销|资金|支付|资格|申领')

def load_registry():
    try:
        raw=REGISTRY.read_bytes()
        if not hmac.compare_digest(digest_bytes(raw),REGISTRY_SHA):return None
        return json.loads(raw)
    except (OSError,ValueError):return None

def requested_year(question,facts):
    years={int(x) for x in YEAR.findall(question)}
    purchase_date=str(facts.get('purchase_date') or '')
    if re.fullmatch(r'20\d{2}-\d{2}-\d{2}',purchase_date):
        try:years.add(date.fromisoformat(purchase_date).year)
        except ValueError:pass
    return years

def route_decision(question,facts):
    years=requested_year(question,facts)
    if years=={2027} and NATIONAL_TOPIC.search(question) and NATIONAL_SCOPE.search(question):return 'national2027'
    if not DOMAIN.search(question) and not facts:return None
    if OTHER.search(question) and not re.search(r'家电|数码|手机|冰箱|平板|空调|智能眼镜',question):return None
    if question.startswith('适用年份待确认：'):return 'ambiguous'
    if not years:return 'current' if CURRENT.search(question) else 'year_missing'
    if years=={2025} and historical_pause_request(question,facts):return 'pause2025'
    if years=={2025} and CURRENT.search(question):return 'current'
    if years=={2025} and re.search(r'(?:年度|活动).{0,15}(?:截止|结束)|(?:截止|结束).{0,15}(?:年度|活动)',question):return 'legacy_deadline_unknown'
    if years-{2025,2026,2027}:return 'unsupported_year' if len(years)==1 else 'ambiguous'
    if not years.intersection({2026,2027}):return None
    if years=={2025,2026} and COMPARISON.search(question) and not CURRENT.search(question):
        if AMOUNT.search(question):return 'ambiguous'
        if re.search(r'(?:年度|活动).{0,12}(?:截止|结束)|(?:截止|结束).{0,12}(?:年度|活动)',question):return 'compare_deadline'
        if re.search(r'发票|截止|配送|签收|开票|安装|送货',question):return 'ambiguous'
        if re.search(r'流程|申领|领取|办理|渠道|平台|有效期',question):return 'compare_procedure'
        return 'compare'
    if years=={2026,2027} and DELIVERY.search(question) and not PURCHASE27.search(question) and not re.search(r'2027年.*(?:能领|能补|补贴多少)',question):return 'delivery'
    if len(years)>1:return 'ambiguous'
    if years=={2027}:return 'current'
    if DELIVERY.search(question) and re.search(r'已购|买的|买了|购买了|已下单|旧订单',question) and not re.search(r'新买|新购|重新申请|再申请',question):return 'delivery'
    if CURRENT.search(question):return 'current'
    if DIGITAL.search(question+' '+str(facts.get('product_category') or '')) and (facts.get('purchase_amount')==6000 or re.search(r'(?<!\d)(?:6000|6,000)(?:\.0+)?\s*(?:元|块|[，。？?]|$)|六千(?:元|块)',question)):return 'threshold'
    if DELIVERY.search(question):return 'delivery'
    if re.search(r'发票|开票|票据|抬头',question):return 'invoice'
    if re.search(r'截止|最后|结束|资金|逾期|用券|过期',question):return 'deadline'
    if re.search(r'怎么|如何|流程|申领|领取|资格|核销|平台|办理',question) and not AMOUNT.search(question):return 'claim'
    if AMOUNT.search(question):return 'amount'
    if re.search(r'能领|能申请|能享受|符合条件|可领|算符合',question):return 'personal'
    return 'scope' if re.search(r'范围|品类|哪些|覆盖|家电|数码|手机|冰箱|平板|眼镜',question) else 'unknown'

def source_row(reg,sid):
    c=reg['clauses'][sid];r=reg['records'][c['record']];text='\n'.join(c['facts'])
    return {**{k:r[k] for k in ('title','reference','published','source_url','source_sha256','retrieved_at')},**{k:r[k] for k in ('policy_year','issued') if k in r},'id':sid,'source_id':sid,'issuer':r.get('issuer','济南市商务局'),'page':1,'source_format':r.get('source_format','official_html_summary'),'section':r['web_sections'][c['section']],'clause':r['web_sections'][c['section']],'excerpt':text,'excerpt_sha256':digest_bytes(text.encode()),'validity':'national_context_local_unverified' if r.get('policy_year')==2027 else 'historical_archive_only','matched_terms':[c['section']]}

def build_version_answer(question,facts):
    decision=route_decision(question,facts)
    if decision is None:return None
    supplemental=decision in ('pause2025','national2027')
    requested_decision=decision
    reg=load_supplement() if supplemental else load_registry()
    registry_sha=SUPPLEMENT_SHA if supplemental else REGISTRY_SHA
    keys=[];status='archive_only';title='2026年度历史政策';lead='以下属于2026年度济南活动，不是2027年新申请规则。';nextstep='请以官方文件及主管部门核实的个人情况为准。'
    if not reg:
        decision='registry_invalid';status='unverified_answer';title='补充官方来源无法核验' if supplemental else '2026来源无法核验';lead='本地来源登记缺失或摘要不匹配，暂不提供政策结论。'
        if supplemental:nextstep='请核对相应年度官方原件和个人实际情况；不得用旧规则替代。'
    elif decision=='pause2025':
        status='unverified_answer';title='2025活动暂停及旧资格核销';lead='济南市商务局2025年12月1日公告明确，12月3日24时起暂停家电、手机等数码购新补贴。暂停前已取得的资格仅可在原有效期内核销；本次不确认有效券、后续恢复或个人金额。';keys=['P25-PAUSE'];nextstep='核对原领券时间、实际资格有效期和核销记录，及是否有适用的后续官方调整；向原商家或主管部门确认。不要套用年底或2027规则。'
    elif decision=='national2027':
        status='unverified_answer';title='2027国家通知已核对，济南地方待核实';lead='国家发展改革委、财政部发布了2027年以旧换新通知和附件，国家支持重点与往年不同。该文件不是济南办理细则；未核到济南相应现行实施来源，不判断个人资格、办理渠道或金额。';keys=['N27-NOTICE','N27-ATTACHMENT'];nextstep='可展开国家通知和附件核对支持范围；若要在济南实际办理，请等候或核实当地主管部门正式实施细则、开始时间、商品范围和资格。'
    elif decision=='current':
        status='unverified_answer';title='2027新申请仍待核实';lead='不能把2026年历史活动视为2027年的新补贴资格或资金余额。';keys=['V26-DEADLINE'];nextstep='请确认实际购买日期；新购买或新领券还需核对最新官方文件。'
    elif decision=='year_missing':
        status='unverified_answer';title='先确认购买年份';lead='若是现在咨询，2027年新申请政策和个人资格尚未核实；不能默认套用2025年历史规则。';keys=['V26-DEADLINE'];nextstep='请确认实际购买日期，或说明只是查询哪个年度的历史文件。'
    elif decision=='ambiguous':
        status='unverified_answer';title='请明确适用年份';lead='本次商品或适用年份尚未确认，不能把旧年度规则与新申请混用。';nextstep='请说明是比较两年政策、2026年已购订单履约，还是2027年新购买。'
    elif decision=='legacy_deadline_unknown':
        status='unverified_answer';title='2025年度活动截止尚未核实';lead='本地已核2025文书和历史计算审阅窗口均不能证明官方年度活动最终截止，因此不使用范围或领取有效期条款替代。';nextstep='请向主管部门核对2025年度正式结束公告及原交易状态。'
    elif decision=='unsupported_year':
        status='unverified_answer';title='这个政策年份尚未核验';lead='所问年度不在本地已核验的2025、2026历史版本范围内，不能用其他年份条款替代。';nextstep='请核对该年度的官方文件；如希望查询2025或2026历史规定，请明确对应年度。'
    elif decision=='threshold':
        status='unverified_answer';title='6000元边界尚不能确认';lead='2026年实施细则与截止公告的数码商品价格边界措辞不同，恰好6000元不能据此确认资格。';keys=['V26-SCOPE','V26-END-SCOPE'];nextstep='请向官方核对该商品实际适用口径及资格，不自动计算金额。'
    elif decision=='delivery':
        title='2026年已购商品履约截止';lead='2027年1月15日是2026年度已购商品的配送、安装或签收截止，不是2027年新购买申请截止。';keys=['V26-DEADLINE','V26-DELIVERY'];nextstep='消费者核对原订单是否按时完成用券、发票及签收，并联系原销售企业或主管部门核实。'
    elif decision=='deadline':
        title='2026年度活动截止时间';keys=['V26-DEADLINE'];nextstep='先核对原订单的用券、开票及履约日期；不能按2027年新申请办理。'
    elif decision=='invoice':
        title='2026年历史发票与截止要求';keys=['V26-INVOICE','V26-DEADLINE'];nextstep='核对实名发票和原交易日期，联系销售企业确认实际履约。'
    elif decision=='claim':
        title='2026年历史申领及使用流程';keys=['V26-CLAIM','V26-DEADLINE'];nextstep='这些是活动期间的历史渠道，不代表当前可申请；如查询旧订单请核对当时状态。'
    elif decision=='scope':
        title='2026年历史补贴范围';keys=['V26-SCOPE','V26-END-SCOPE'];nextstep='向官方核实具体目录及历史订单资格；地方自主品类未完成来源校验。'
    elif decision=='personal':
        status='unverified_answer';title='个人历史资格尚不能确认';lead='只能核对2026年度公开范围和截止，不代表个人资格、商品目录或资金余额已确认。';keys=['V26-SCOPE','V26-DEADLINE']
    elif decision=='amount':
        status='unverified_answer';title='2026金额暂不测算';lead='2026年计算规则尚未完整验收，不沿用2025年的计算器或确认个人金额。';keys=['V26-SCOPE','V26-DEADLINE'];nextstep='本阶段仅支持历史文件和截止日期核对，不提供金额或个人资格结论。'
    elif decision=='compare':
        title='2025与2026历史范围对比';lead='两年不同版本不得混用；仅比较已经核验的覆盖范围与日期，不比较个人金额。';keys=['V26-SCOPE','V26-END-SCOPE','V26-DEADLINE']
    elif decision=='compare_procedure':
        title='2025与2026历史申领流程对比';lead='只比较同一办理维度的两份历史证据，不代表现在可申请。';keys=['V26-CLAIM','V26-DEADLINE'];nextstep='按实际购买年份核对当时流程和旧单状态；现在申请须另核官方最新文件。'
    elif decision=='compare_deadline':
        status='unverified_answer';title='2025年度截止未核实；2026已核对';lead='已有2025归档没有独立核验年度活动最终截止日期；本地审阅窗口不能当作官方活动截止。仅能说明2026公告明确的历史截止。';keys=['V26-DEADLINE'];nextstep='请向主管部门核对2025年度正式结束公告及原订单；不要把2026截止套给2025。'
    else:
        status='unverified_answer';title='2026问题暂无法确认';lead='当前核验范围仅限已注册的历史家电数码文件，不推断其他政策。'
    rows=[source_row(reg,k) for k in keys] if reg else []
    if decision=='compare':
        from policy_evidence import answer_evidence
        old=[]
        for q,sid in [('2025济南家电补贴范围','A1'),('2025济南手机数码补贴范围','D1')]:
            old.extend({**s,'source_id':s['id']} for s in answer_evidence(q,'documents',{}).get('sources',[]) if s['id']==sid)
        if {s['id'] for s in old}=={'A1','D1'}:
            lead+=' 2025家电归档列12类、数码3类；2026细则的全国统一家电范围为6类、数码和智能产品4类（增加智能眼镜）；晚期地方自主品类另有规定。';rows=old+rows
        else:status='unverified_answer';lead='旧年来源未能完整核对，不能作两年差异结论。';rows=[]
    if decision=='compare_procedure':
        from policy_evidence import answer_evidence
        from policy_answer_selection import classify
        groups=classify(question,facts)['groups'] or ['appliance','digital'];old=[];expected=[]
        for group in groups:
            q,sid=('2025济南家电资格领取流程','A4') if group=='appliance' else ('2025济南手机数码资格领取流程','D4')
            expected.append(sid);old.extend({**s,'source_id':s['id']} for s in answer_evidence(q,'documents',{}).get('sources',[]) if s['id']==sid)
        if {s['id'] for s in old}==set(expected):
            lead+=' 2025归档列明泉城购实名认证领资格；2026活动公告还列明爱山东及公告电商渠道。两年所引领取条款均说明资格2个自然日内使用、每类3次机会。';rows=old+rows
        else:status='unverified_answer';lead='旧年同对象申领来源缺失，不能比较两个年度的流程。';rows=[]
    checks=['实际个人资格','实际资金余额','具体商品目录及交易状态','现行政策']
    if requested_decision=='pause2025':checks=['是否于2025年12月3日24时前实际领取资格','原资格有效期及核销记录','后续官方调整及实际订单状态','实际个人资格及资金']
    elif requested_decision=='national2027':checks=['济南地方实施细则与开始时间','具体商品品类及办理入口','个人资格与资金余额','国家通知及后续官方解释']
    eligibility={'state':'unknown','label':'尚未确认个人资格','required_checks':checks}
    validity={'state':'versioned_historical_only','current_policy_verified':False,'snapshot_status':'verified_local_source_notes' if reg else 'registry_unavailable','snapshot_sha256':registry_sha if reg else None,'reviewed_archive_from':'2026-01-01','snapshot_period_end':'2026-12-31','schema_version':SCHEMA,'note':'2026历史来源，不是2027新申请；网页在记录时实际HTTP200，非实时同步。'}
    if supplemental:
        validity.update(state='supplemental_official_context',reviewed_archive_from='2025-12-01' if requested_decision=='pause2025' else '2026-12-29',snapshot_period_end='不核定',note='官方暂停公告不等于年度最终结束证明；旧资格仅看原有效期。' if requested_decision=='pause2025' else '国家2027政策文件已核对；济南地方实施及个人资格仍未核实。')
    limitations=['未验证个人资格、资金余额或2027新政策','未验收2026计算器；不返回个人金额','网页段落为简洁核对摘要，不是逐字全文；原始HTML hash为抓取时测量，局部登记另有摘要。']
    if supplemental:limitations=['补充官方文件为抓取时核对摘要；不是实时同步','国家文件不等于地方实施及个人资格；未核实地方2027、原券、资金或后续调整','不进行任何补充来源个人金额计算']
    ops=[{'operation':'核对年份','status':'complete','detail':decision},{'operation':'检查本地版本来源','status':'complete' if reg else 'blocked','detail':validity['snapshot_status']},{'operation':'个人资格与金额','status':'not_evaluated','detail':'不做资格或金额判断'}]
    view={'kind':'documents' if status=='archive_only' else 'unknown','title':title,'body':lead,'next':nextstep}
    sel={'kind':'versioned_policy','version':'2025-pause' if requested_decision=='pause2025' else '2027-national' if requested_decision=='national2027' else '2026','decision':decision,'complete':status=='archive_only','groups':[],'dimension':None,'selected_ids':[s['id'] for s in rows],'missing_ids':[],'retrieval_query':question}
    inputs={k:{'value':None,'state':'not_evaluated'} for k in ('product_category','purchase_date','energy_level','purchase_amount')}
    needs_date=decision in ('year_missing','current') and not requested_year(question,facts)
    required=['purchase_date'] if needs_date else []
    follow=[{'field':'purchase_date','label':'实际购买日期','state':'confirmation_required','question':'请确认实际购买日期；如果尚未购买，请说明计划购买年份。'}] if needs_date else []
    base={'status':status,'intent':'documents','mode':'documents','candidate_facts':{},'confirmed_facts':{},'required_facts':required,'question':question,'summary':lead,'presentation':view,'sources':rows,'follow_up':follow,'inputs':inputs,'historical_amount':None,'formula':None,'eligibility':eligibility,'validity':validity,'limitations':limitations,'operations':ops,'next_step':nextstep,'selection':sel}
    audit={**base,'audit_schema':SCHEMA,'request':{'question':question,'facts':facts},'evidence_id':digest_bytes(canonical_json({'question':question,'sources':[s['id'] for s in rows],'registry':validity['snapshot_sha256']}))[:20],'source_integrity':{'unique_sources':len({s['source_sha256'] for s in rows}),'status':validity['snapshot_status']},'field_provenance':{}}
    audit['audit_digest']=envelope_digest(audit);return {**base,'evidence':audit}

def replay_version_audit(audit):
    try:
        if audit.get('audit_schema')!=SCHEMA or len(canonical_json(audit))>160000 or not hmac.compare_digest(audit.get('audit_digest',''),envelope_digest(audit)):raise ValueError('invalid digest')
        req=audit['request'];fresh=build_version_answer(req['question'],req['facts'])['evidence']
        if fresh.get('validity',{}).get('snapshot_status')!='verified_local_source_notes':raise ValueError('source missing')
        if not hmac.compare_digest(fresh['audit_digest'],audit['audit_digest']) or canonical_json(fresh)!=canonical_json(audit):raise ValueError('not equal')
        return {'status':'REPRODUCED','explanation':'已用当前本地已核验对应官方版本登记重新生成相同答复。' if fresh.get('selection',{}).get('version')!='2026' else '已用当前本地已核验2026版本登记重新生成相同历史答复。','evidence_id':fresh['evidence_id'],'audit_digest':fresh['audit_digest'],'eligibility':'unknown','historical_amount':None}
    except (ValueError,TypeError,KeyError,AttributeError):return {'status':'UNKNOWN','explanation':'版本、来源或证据不一致，未能重放。','historical_amount':None,'eligibility':'unknown'}
