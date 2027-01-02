"""Deterministic route metadata derived from selected verified source rows; not a new rule or audit signature."""
from policy_year_version import requested_year
SCHEMA='policy-version-provenance/v1'
MISSING={'missing_archive','archive_extract_failed','archive_digest_mismatch','registry_unavailable','missing_rule_file','unreviewed_revision','runtime_revision_mismatch','missing_source','invalid_json'}
DECISIONS={'year_missing':'year_confirmation_required','current':'current_unknown','threshold':'boundary_conflict','ambiguous':'year_conflict','registry_invalid':'source_unavailable','unsupported_year':'unsupported_year','legacy_deadline_unknown':'unverified','compare':'historical_comparison','compare_procedure':'historical_comparison','compare_deadline':'partial_comparison','pause2025':'historical_pause','national2027':'national_context'}

def _calculation(d):
    if d.get('status')=='historical_estimate' and d.get('formula') is not None and d.get('historical_amount') is not None:return 'historical_estimate'
    if d.get('required_facts'):return 'needs_confirmation'
    if d.get('status')=='archive_only':return 'not_requested'
    return 'withheld'

def attach_version_audit(d,question,facts):
    selected=d.get('selection',{});decision=selected.get('decision');rows=d.get('sources',[]);validity=d.get('validity',{});sources=[]
    for s in rows:
        sid=s['id'];fmt=s.get('source_format')
        year=2026 if sid.startswith('V26-') and fmt=='official_html_summary' else 2025 if sid.startswith(('A','D')) or sid=='P25-PAUSE' and fmt=='official_html_summary' else 2027 if sid.startswith('N27-') and fmt in ('official_html_summary','official_pdf_summary') else None
        if year is None:continue
        role='national_context' if decision=='national2027' else 'historical_context' if decision in ('current','year_missing') else 'comparison_basis' if decision in ('compare','compare_procedure','compare_deadline') else 'historical_basis'
        if fmt=='official_html_summary':location={'kind':'official_web_section','section':s.get('section'),'source_url':s.get('source_url'),'retrieved_at':s.get('retrieved_at')}
        elif fmt=='official_pdf_summary':location={'kind':'official_web_pdf','page':s.get('page'),'section':s.get('section'),'source_url':s.get('source_url'),'retrieved_at':s.get('retrieved_at')}
        else:location={'kind':'pdf_page','page':s.get('page'),'page_end':s.get('page_end',s.get('page'))}
        sources.append({'source_id':sid,'year':year,'role':role,'reference':s.get('reference'),'published':s.get('published'),'source_sha256':s.get('source_sha256'),'excerpt_sha256':s.get('excerpt_sha256'),'location':location})
    requested=sorted(requested_year(question,facts));years=sorted({x['year'] for x in sources});ids={x['source_id'] for x in sources};state=DECISIONS.get(decision)
    if decision in ('compare','compare_procedure') and d.get('status')!='archive_only':state='source_unavailable'
    if state is None:
        if validity.get('snapshot_status') in MISSING:state='source_unavailable'
        elif years==[2025]:state='historical_2025'
        elif years==[2026]:state='historical_2026'
        else:state='unverified'
    boundaries=[]
    if any(i.startswith(('A','D')) for i in ids):
        # 2025 document excerpts do not establish annual official closure. The calculation window is only the reviewed local scope.
        note='仅支持已核验文书和本地历史核算窗口；年度官方截止未核验。'
        if d.get('status')=='historical_estimate':note=f"本地核算审阅区间：{validity.get('reviewed_archive_from')}至{validity.get('snapshot_period_end')}；这不是官方年度截止；测算还受后续已核暂停公告限制。"
        boundaries.append({'kind':'reviewed_2025_scope','year':2025,'label':'2025归档审阅范围','note':note,'source_ids':sorted(i for i in ids if i.startswith(('A','D')))})
    if 'P25-PAUSE' in ids:boundaries.append({'kind':'activity_suspension','year':2025,'date':'2025-12-03 24:00','label':'2025年活动暂停','note':'暂停前已获资格仅可在原有效期内核销；不是无条件延至年底。','source_ids':['P25-PAUSE']})
    if 'V26-SCOPE' in ids:boundaries.append({'kind':'activity_start','year':2026,'date':'2026-01-01','label':'2026活动历史启动','source_ids':['V26-SCOPE']})
    if 'V26-DEADLINE' in ids:
        boundaries.extend([{'kind':'voucher_invoice_cutoff','year':2026,'date':'2026-12-31','label':'2026历史用券及开票截止','source_ids':['V26-DEADLINE']},{'kind':'old_order_fulfillment_cutoff','year':2026,'date':'2027-01-15','label':'2026已购商品配送/安装/签收截止','note':'不代表2027新申请截止。','source_ids':['V26-DEADLINE']},{'kind':'funds_limit','year':2026,'label':'2026资金限制','note':'资金用完即止；实际余额未核。','source_ids':['V26-DEADLINE']}])
    conflicts=[]
    if {'V26-SCOPE','V26-END-SCOPE'}<=ids:conflicts.append({'kind':'price_boundary','source_ids':['V26-SCOPE','V26-END-SCOPE'],'note':'两份2026文件对6000元价格边界措辞不同，需官方核实。'})
    elif decision=='ambiguous':conflicts.append({'kind':'ambiguous_year_or_dimension','source_ids':[],'note':'多个年份或询问维度不能安全合并，需明确年份。'})
    comparison=None
    if decision in ('compare','compare_procedure','compare_deadline'):
        comparison={'dimension':{'compare':'scope','compare_procedure':'procedure','compare_deadline':'annual_deadline'}[decision],'reviewed_years':years,'missing_years':[y for y in (2025,2026) if y not in years],'complete':d.get('status')=='archive_only'}
    audit={'schema':SCHEMA,'state':state,'requested_years':requested,'source_years':years,'sources':sources,'boundaries':boundaries,'conflicts':conflicts,'comparison':comparison,'calculation_state':_calculation(d),'current_policy_verified':False,'eligibility':'unknown','source_integrity_note':'从已核答复来源派生；原证据包及其重放仍为原始完整记录，非政府签名。'}
    return {**d,'selection':{**selected,'version_audit':audit}}
