"""Offline evidence-first policy Q&A, using reviewed local archive only.

The event trail records observable operations and results, not model reasoning.
No remote retrieval, generation, storage, or individual eligibility decisions.
"""
from datetime import date
from io import BytesIO
import hashlib
import json
import re

import policy_provenance as prov
from tools import SubsidyCalculator
from nodes.policy_appliance_gate_candidate import historical_appliance, guarded_amount
from nodes.policy_request_gate_candidate import _category_rules, _text_categories, _explicit_category
from nodes.policy_purchase_date_candidate import parse_purchase_date
from nodes.policy_context_candidate import collect_appliance_context
from nodes.policy_amount_candidate import ALIASES, _MONEY

SCHEMA = "policy-evidence/v1"
TITLE = "关于印发《济南市2025年家电以旧换新补贴实施细则》的通知"
REF = "济商务字〔2025〕5号"
ISSUER = "济南市商务局等四部门"
LABELS={"product_category":"产品品类","purchase_date":"实际购买日期","energy_level":"能效或水效等级","purchase_amount":"优惠后实际成交价"}
QUESTIONS={"product_category":"确认是一件什么家电？请勿混填多件。","purchase_date":"请给实际购买日期（YYYY-MM-DD），不要填写咨询或开票日期。","energy_level":"请确认产品标识上的能效等级。","purchase_amount":"请确认这件商品优惠后的实际成交价（元），不要混用预算或多件合计。"}
REASONS={
 "current_or_future_date_unverified":"当前或未来规则未有审阅证据，不能测算。",
 "no_reviewed_archive_for_date":"该日期不在本地已审阅历史归档范围内。",
 "historical_suspension_unresolved":"2025年度活动从12月3日24时暂停；此前领到的资格仅在有效期核销。未核验原资格或后续恢复公告，不自动计算金额。",
 "historical_suspension_source_unavailable":"晚期购买日期缺少已核验的补充边界来源，不能沿用历史规则自动测算。",
 "unverified_category_or_tier":"该品类或等级不能从已审阅条款计算。",
 "unverified_minimum_purchase":"归档条款未能独立确认最低成交价，不能据此给出金额。",
 "no_reviewed_matching_rule":"品类与已审阅配置未匹配。",
 "invalid_purchase_amount":"成交价无效，不能计算。",
 "conflicting_rule_groups":"同日期同品类存在多个规则，必须人工核验。",
 "archive_digest_mismatch":"归档原文摘要不一致，未采用。",
 "missing_archive":"已审阅原文不可用，未采用。",
 "missing_rule_file":"规则配置文件不可用。",
 "unreviewed_revision":"规则版本与审阅摘要不一致。",
 "runtime_revision_mismatch":"运行规则与审阅版本不一致。",
 "missing_source":"规则缺少来源。",
 "invalid_json":"规则数据无效或重复键。",
 "unverified_topic":"此主题未纳入本地已审阅证据范围。"}
SPECS=(
 ("A1",3,"第一条补贴范围","第二条",("家电","品类","范围","冰箱","电视","洗衣机","空调","电脑","热水器","净水器","洗碗机","微波炉","电饭煲"),"补贴范围"),
 ("A2",4,"第二条补贴标准","第二章",("补贴","标准","计算","多少钱","金额","能效","水效","上限","比例","成交价"),"补贴标准"),
 ("A4",4,"第四条补贴资格领取","第五条",("申请","资格","领取","实名","名额","核销","平台","办理","流程"),"资格领取流程"),
)
def _normalize(text):
    return re.sub(r"\s+","",text)
def retrieve_archive(question, calculation=False):
    """Retrieve anchored verbatim excerpts from the hash-verified PDF."""
    try:
        raw=prov.ARCHIVE_PATH.read_bytes()
    except OSError:
        return "missing_archive",[]
    if prov.sha(raw)!=prov.ARCHIVE_SHA:
        return "archive_digest_mismatch",[]
    try:
        import pymupdf as fitz
        with fitz.open(stream=raw,filetype="pdf") as pdf:
            pages={i:_normalize(pdf[i-1].get_text()) for i in (3,4)}
    except Exception:
        return "archive_extract_failed",[]
    result=[]
    for sid,page,start,end,terms,label in SPECS:
        text=pages[page]; a=text.find(start)
        if a<0:continue
        b=text.find(end,a+len(start))
        excerpt=text[a:b if b>=0 else len(text)].strip()
        # Header/footer page numbers aren't meaningful legal text.
        excerpt=re.sub(r"—\d+—$","",excerpt)
        if not excerpt:continue
        matches=[t for t in terms if t in question]
        score=len(matches)
        if not calculation and not score:continue
        result.append({"id":sid,"title":TITLE,"reference":REF,"issuer":ISSUER,
                       "published":"2025-01-20","page":page,"clause":label,
                       "excerpt":excerpt,"source_sha256":prov.ARCHIVE_SHA,
                       "validity":"historical_archive_only","matched_terms":matches,"retrieval_score":score})
    result.sort(key=lambda c:(-c["retrieval_score"],c["id"]))
    return ("archive_verified" if result else "no_relevant_clause"),result

DIGITAL_ARCHIVE_PATH=prov.ROOT / "市级消费活动政策" / "关于印发《济南市2025年手机、平板、智能手表（手环）购新补贴实施细则》的通知(1).pdf"
DIGITAL_SHA="d206a43bc5c8e3b07afb956f6b8782a286508527178ca43556df5548e00ec1bc"
def retrieve_digital_archive(question):
    # Document-only: existing local digital amount configuration does not have
    # a complete reviewed rule contract, so no arithmetic is enabled here.
    try: raw=DIGITAL_ARCHIVE_PATH.read_bytes()
    except OSError:return "missing_archive",[]
    if prov.sha(raw)!=DIGITAL_SHA:return "archive_digest_mismatch",[]
    try:
        import pymupdf as fitz
        with fitz.open(stream=raw,filetype="pdf") as d:
            p3=_normalize(d[2].get_text());p4=_normalize(d[3].get_text())
    except Exception:return "archive_extract_failed",[]
    specs=(
        ("D1",3,3,p3,"第一条补贴时间及范围","第二条",("时间","范围","目录","手机","平板","手表","手环","数码"),"补贴时间及范围"),
        ("D2",3,4,p3+p4,"第二条补贴标准","第二章",("补贴标准","标准","价格","比例","上限","金额"),"补贴标准原文"),
        ("D4",4,4,p4,"第四条补贴资格领取","第五条",("申请","资格","领取","平台","实名","名额","流程"),"资格领取流程"),
    )
    records=[]
    for sid,page,page_end,text,start,end,terms,clause in specs:
        a=text.find(start);b=text.find(end,a+len(start)) if a>=0 else -1
        if a<0 or b<0:continue
        excerpt=re.sub(r"—\d+—","",text[a:b])
        hits=[t for t in terms if t in question]
        if not hits:continue
        records.append({"id":sid,"title":"关于印发《济南市2025年手机、平板、智能手表（手环）购新补贴实施细则》的通知",
            "reference":"济商务字〔2025〕6号","issuer":"济南市商务局等五部门","published":"2025-01-23","page":page,"page_end":page_end,
            "clause":clause,"excerpt":excerpt,"source_sha256":DIGITAL_SHA,"validity":"historical_archive_only","matched_terms":hits,"retrieval_score":len(hits)})
    records.sort(key=lambda r:(-r["retrieval_score"],r["id"]))
    return ("archive_verified" if records else "no_relevant_clause"),records

def _categories(calc):
    cats=set()
    for key in prov.RULE_GROUPS:
        r=calc.rules.get(key,{})
        if isinstance(r,dict) and isinstance(r.get("categories"),list):
            cats.update(x for x in r["categories"] if isinstance(x,str))
    return sorted(cats)
def _conflicts(params, question, categories, missing):
    conflicts=[]
    canon, aliases=_category_rules(categories,ALIASES)
    hits=_text_categories(question,canon,aliases)
    invalid, explicit=_explicit_category(params,set(canon),aliases)
    if "product_category" in missing and (len(hits)>1 or len(explicit)>1 or (hits and explicit and hits!=explicit)):
        conflicts.append("product_category")
    values=set()
    for match in _MONEY.finditer(question):
        try:values.add(float((match.group(1) or match.group(2)).replace(",","")))
        except (ValueError,TypeError,OverflowError): pass
    if "purchase_amount" in missing and (len(values)>1 or (values and params.get("purchase_amount") is not None and guarded_amount(params,question) is None)):
        conflicts.append("purchase_amount")
    parsed=parse_purchase_date(params.get("purchase_date"),question)
    if "purchase_date" in missing and ("conflict" in parsed.get("reason","") or "multiple" in parsed.get("reason","")):
        conflicts.append("purchase_date")
    energies=set(re.findall(r"(?<!\d)(?:1级能效|2级能效|1级水效)",question))
    if params.get("energy_level"):energies.add(params["energy_level"])
    if "energy_level" in missing and len(energies)>1:conflicts.append("energy_level")
    return conflicts
def _operation(name,status,detail):
    return {"operation":name,"status":status,"detail":detail}
def _base_answer_evidence(question, mode="estimate", facts=None, *, as_of=None):
    as_of=as_of or date.today();facts=facts or {};calc=SubsidyCalculator()
    snap=prov.read_approved_snapshot(calc,as_of=as_of)
    categories=_categories(calc) if snap.ok else []
    question=question.strip()
    # A document query can retrieve the prior law, but never claim current applicability.
    is_appliance=any(word in question for word in ("家电","冰箱","电视","洗衣机","空调","热水器","电脑","洗碗机","净水器","微波炉","电饭煲","能效","水效")) or bool(facts.get("product_category"))
    digital=any(word in question for word in ("手机","平板","手表","手环","数码"))
    automobile=any(word in question for word in ("汽车","新能源车"))
    other_product=digital or automobile
    from policy_boundary_supplement import pause_route,pause_metadata
    from policy_year_version import requested_year
    pause_request=requested_year(question,facts)=={2025} and pause_route(question,facts) and not automobile
    if pause_request:
        archived_status,sources="no_relevant_clause",[]
    elif mode=="documents" and digital and not automobile:
        archived_status,sources=retrieve_digital_archive(question)
        if is_appliance:
            a,additional=retrieve_archive(question)
            sources=sources+additional
            sources.sort(key=lambda c:(-c["retrieval_score"],c["id"]))
            if sources:archived_status="archive_verified"
    else:
        archived_status,sources=retrieve_archive(question,calculation=(mode=="estimate" and is_appliance)) if is_appliance and not other_product else ("no_relevant_clause",[])
    if mode=="documents" and not pause_request:
        from policy_citizen_clauses import retrieve_extended
        if is_appliance and not automobile:sources+=retrieve_extended(question,'appliance')
        if digital and not automobile:sources+=retrieve_extended(question,'digital')
        if sources:archived_status='archive_verified'
    status="unverified_rule";reason="";formula=None;amount=None;context={};missing=[];conflicts=[];provenance_state=snap.code;boundary_source=None
    if pause_request:
        boundary_source=pause_metadata()
        provenance_state="historical_suspension_unresolved" if boundary_source else "historical_suspension_source_unavailable"
        status="unverified_rule" if boundary_source else "source_unavailable"
        reason=REASONS[provenance_state]
    elif mode=="documents":
        if sources:
            status="archive_only";reason="检索到已审阅的历史归档条款，仅说明当时文件记载；当前政策尚未核实。"
        else:
            status="source_unavailable" if archived_status not in {"archive_verified","no_relevant_clause"} else "no_relevant_archive"
            reason=REASONS.get(archived_status,"本地已审阅归档没有与该主题明确匹配的条款。")
    elif not snap.ok:
        status="source_unavailable";reason=REASONS.get(snap.code,"规则来源或版本不可核验。")
    elif not is_appliance or other_product:
        status="no_relevant_archive";reason=REASONS["unverified_topic"] if not is_appliance else "问题同时涉及未核验的其他产品，不能按单件家电自动测算。请单独确认家电事实。";sources=[]
    else:
        # Existing gate is reused; actual rule arithmetic never runs on missing/conflicting inputs.
        result=historical_appliance(calc,facts,question,public=True)
        context=result.get("context") or {}
        missing=result.get("missing_fields",[]) if result.get("kind")=="clarification" else []
        conflicts=_conflicts(facts,question,categories,missing)
        if conflicts:
            status="conflicting_facts";reason="输入包含互相冲突的字段，必须确认唯一值后才能核验。"
        elif missing:
            status="missing_facts";reason="需要补齐单件商品的事实，不能自动采用默认值。"
        elif result.get("policy_provenance",{}).get("status")=="reviewed_historical_estimate" and result.get("subsidy") is not None and {"A1","A2"}.issubset({x["id"] for x in sources}):
            status="historical_estimate";amount=result["subsidy"]
            rule=snap.data["rules"][prov.ARCHIVE_GROUP];level=context["energy_level"];rate=rule["tiers"][level];price=context["purchase_amount"];cap=rule["max_per_item"]
            formula={"input_price":price,"nominal_rate":rate,"uncapped":price*rate,"cap":cap,"historical_estimate":amount,"source_id":"A2","expression":"min(优惠后成交价 × 归档比例, 归档单件上限)"}
            reason="已完成已审阅历史条款的算术测算，不代表当前政策、实际申请资格或可领取金额。"
        else:
            code=result.get("policy_provenance",{}).get("reason","archive_clause_unavailable")
            status="outside_verified_period" if code in {"current_or_future_date_unverified","no_reviewed_archive_for_date"} else "unverified_rule"
            reason=REASONS.get(code,"历史规则或对应原文不足，未自动计算金额。")
            provenance_state=code
            boundary_source=result.get("policy_provenance",{}).get("boundary_source")
    # Unknown is never zero; qualifying state is purposefully separate from historical arithmetic.
    inputs={name:{"label":LABELS[name],"value":context.get({"product_category":"category"}.get(name,name),facts.get(name)),
                   "state":"conflict" if name in conflicts else "missing" if name in missing else "resolved" if context.get({"product_category":"category"}.get(name,name)) is not None else "not_evaluated"} for name in LABELS}
    follow=[{"field":k,"label":LABELS[k],"question":QUESTIONS[k],"state":"conflict" if k in conflicts else "missing"} for k in LABELS if k in missing or k in conflicts]
    trace=[
      _operation("输入核验","blocked" if missing or conflicts else "complete" if status=="historical_estimate" else "not_evaluated",f"{len(missing)}项待确认，{len(conflicts)}项冲突" if missing or conflicts else "按当前请求选择证据流程"),
      _operation("版本与原文校验","complete" if snap.ok and archived_status=="archive_verified" else "blocked",f"规则版本：{snap.code}；归档：{archived_status}"),
      _operation("归档条款检索","complete" if sources else "blocked",f"匹配 {len(sources)} 条已校验归档段落"),
      _operation("适用性与计算","complete" if formula else "blocked" if mode=="estimate" else "not_evaluated",reason),
      _operation("实际申请资格","requires_official_check","系统没有接入实际目录、个人资格和资金余额；未作资格结论"),
    ]
    output={"schema":SCHEMA,"status":status,"summary":reason,"question":question,"mode":mode,
            "assessed_on":as_of.isoformat(),"inputs":inputs,"follow_up":follow,
            "historical_amount":amount,"formula":formula,
            "eligibility":{"state":"unknown","label":"实际资格尚未核验","required_checks":["官方产品目录及参与商户","个人资格与活动剩余名额","购买凭证、最终成交价与官方办理期限"]},
            "validity":{"state":"archived_scope_only","current_policy_verified":False,"snapshot_status":provenance_state,"snapshot_sha256":snap.digest,
                        "schema_version":prov.SCHEMA,"reviewed_archive_from":min((x["published"] for x in sources),default="2025-01-20") if mode=="documents" else "2025-01-20","snapshot_period_end":"不核定" if mode=="documents" else "2025-12-31",
                        "note":"历史文书检索仅核验归档文本与发布日期，不核定适用结束日。" if mode=="documents" else "日期来自已审阅归档发布日期及本地配置范围，不能替代现行有效性判断。"},
            "sources":sources,"operations":trace,
            "limitations":["仅使用本地审阅家电/数码归档；数码仅检索原文，不自动测算；不实时查政策、不调用外部模型","原文未独立核实的最小成交价/无标档位不自动计算","历史金额不代表实际可领金额；未核验当前政策"] }
    if boundary_source:
        output["validity"]["boundary_source"]=boundary_source
        output["operations"].append(_operation("补充官方暂停公告核对","complete","固定摘要及原始公开来源SHA已核；不属于原PDF片段匹配。"))
    output["evidence_id"]=hashlib.sha256(json.dumps(output,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()[:24]
    return output


def answer_evidence(question, mode="estimate", facts=None, *, as_of=None):
    from policy_audit import build_audit
    return build_audit(_base_answer_evidence(question,mode,facts,as_of=as_of),question,mode,facts)
