"""Deterministic audit envelope and replay; SHA is integrity, never a signature."""
from datetime import date
import hashlib,hmac,json,re,math
from copy import deepcopy

AUDIT_SCHEMA="policy-evidence-audit/v2"
TRUSTED={
 "a93bbd516ed9c890c34021d62dbbba14be37f888db5414e4f80e4b00e9f18935":{"reference":"济商务字〔2025〕5号","published":"2025-01-20","ids":{"A1":(3,3),"A2":(4,4),"A4":(4,4),"A5":(4,5),"A6":(5,5),"A7F":(6,6)}},
 "d206a43bc5c8e3b07afb956f6b8782a286508527178ca43556df5548e00ec1bc":{"reference":"济商务字〔2025〕6号","published":"2025-01-23","ids":{"D1":(3,3),"D2":(3,4),"D4":(4,4),"D5":(4,4),"D6F":(6,6),"D6A":(5,6)}},
}
FIELD_KEYS=("product_category","purchase_date","energy_level","purchase_amount")
def canonical_json(value):
    # Browser JSON converts 5000.0 to 5000. Canonicalize numerically equivalent
    # integers before hashing; nonfinite values never belong to an audit.
    def normalize(v):
        if isinstance(v,dict):return {k:normalize(x) for k,x in v.items()}
        if isinstance(v,list):return [normalize(x) for x in v]
        if type(v) is float:
            if not math.isfinite(v):raise ValueError("nonfinite audit number")
            return int(v) if v.is_integer() else v
        return v
    return json.dumps(normalize(value),sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")
def digest_bytes(value):
    return hashlib.sha256(value).hexdigest()
def envelope_digest(audit):
    return digest_bytes(canonical_json({k:v for k,v in audit.items() if k!="audit_digest"}))
def normalize_sources(sources):
    """Idempotent dedup. Contradictory identity, reference or untrusted hash fails closed."""
    if not isinstance(sources,list):return "invalid_source_collection",[]
    by={}
    for raw in sources:
        if not isinstance(raw,dict):return "invalid_source_record",[]
        r=deepcopy(raw);source_sha=r.get("source_sha256")
        if not isinstance(source_sha,str):return "untrusted_source",[]
        trusted=TRUSTED.get(source_sha)
        sid=r.get("id");excerpt=r.get("excerpt")
        if not trusted or not isinstance(sid,str) or sid not in trusted["ids"]:
            return "untrusted_source",[]
        if r.get("reference")!=trusted["reference"] or r.get("published")!=trusted["published"] or (r.get("page"),r.get("page_end",r.get("page")))!=trusted["ids"][sid] or not isinstance(excerpt,str) or not excerpt.strip():
            return "invalid_source_metadata",[]
        if not isinstance(r.get("matched_terms",[]),list) or any(not isinstance(x,str) for x in r.get("matched_terms",[])):return "invalid_source_metadata",[]
        if type(r.get("retrieval_score",0)) is not int:return "invalid_source_metadata",[]
        exsha=digest_bytes(excerpt.encode("utf-8"))
        if r.get("excerpt_sha256",exsha)!=exsha:return "source_excerpt_digest_mismatch",[]
        r["excerpt_sha256"]=exsha
        identity=(r["source_sha256"],sid)
        # Retrieval metadata can differ by repeated hit; legal evidence identity cannot.
        if identity in by:
            old=by[identity]
            core=lambda x:{k:v for k,v in x.items() if k not in {"matched_terms","retrieval_score"}}
            if core(old)!=core(r):return "conflicting_source_records",[]
            old["matched_terms"]=sorted(set(old.get("matched_terms",[]))|set(r.get("matched_terms",[])))
            old["retrieval_score"]=max(old.get("retrieval_score",0),r.get("retrieval_score",0))
        else:
            if not isinstance(r.get("matched_terms",[]),list) or any(not isinstance(x,str) for x in r.get("matched_terms",[])):return "invalid_source_metadata",[]
            if type(r.get("retrieval_score",0)) is not int:return "invalid_source_metadata",[]
            r["matched_terms"]=sorted(set(r.get("matched_terms",[])))
            by[identity]=r
    ordered=sorted(by.values(),key=lambda r:(-r.get("retrieval_score",0),r["id"]))
    return ("verified_archive_extracts" if ordered else "no_matching_source"),ordered
def verify_archived_records(sources):
    """Second independent check: source fragment is present in its exact declared PDF pages."""
    if not sources:return "no_matching_source"
    try:
        import pymupdf as fitz
        import policy_provenance as p
        from policy_evidence import DIGITAL_ARCHIVE_PATH,DIGITAL_SHA
        paths={p.ARCHIVE_SHA:p.ARCHIVE_PATH,DIGITAL_SHA:DIGITAL_ARCHIVE_PATH}
        pages={}
        for record in sources:
            sh=record["source_sha256"]
            if sh not in pages:
                raw=paths[sh].read_bytes()
                if digest_bytes(raw)!=sh:return "archive_digest_mismatch"
                with fitz.open(stream=raw,filetype="pdf") as d:
                    pages[sh]={i:re.sub(r"\s+","",d[i-1].get_text()) for i in range(3,7)}
            text="".join(pages[sh][i] for i in range(record["page"],record.get("page_end",record["page"])+1))
            if record["excerpt"] not in re.sub(r"—\d+—","",text) and record["excerpt"] not in text:
                return "source_excerpt_unverified"
        return "verified_archive_extracts"
    except (OSError,ValueError,TypeError,KeyError,RuntimeError):
        return "archive_verification_unavailable"

def field_trace(output,facts):
    refs={s["id"]:s for s in output.get("sources",[])}
    trace={}
    for name in FIELD_KEYS:
        row=output.get("inputs",{}).get(name,{})
        state=row.get("state","not_evaluated")
        input_origin="explicit_user_fact" if name in facts and facts[name] is not None else "user_question_extraction" if state=="resolved" else "not_confirmed"
        source_ids=[];relationship="not_a_verified_personal_fact"
        if name=="product_category" and state=="resolved" and "A1" in refs and isinstance(row.get("value"),str) and row["value"] in refs["A1"]["excerpt"]:
            source_ids=["A1"];relationship="archive_category_scope"
        if name=="energy_level" and state=="resolved" and row.get("value") in {"1级能效","2级能效"} and "A2" in refs:
            source_ids=["A2"];relationship="archive_tier_condition"
        if name=="purchase_amount" and state=="resolved" and "A2" in refs:
            source_ids=["A2"];relationship="archive_calculation_basis_not_user_price"
        if name=="purchase_date" and state=="resolved" and "A1" in refs:
            source_ids=["A1"];relationship="archive_publication_and_snapshot_range_not_user_date"
        trace[name]={"state":state,"value":row.get("value"),"input_origin":input_origin,
            "relation":relationship,"citations":[{"source_id":sid,"page":refs[sid]["page"],"page_end":refs[sid].get("page_end",refs[sid]["page"]),"reference":refs[sid]["reference"],"excerpt_sha256":refs[sid]["excerpt_sha256"]} for sid in source_ids],
            "actual_fact_verified":False}
    return trace
def build_audit(output,question,mode,facts):
    result=deepcopy(output);facts={k:v for k,v in (facts or {}).items() if k in FIELD_KEYS and v is not None}
    status,sources=normalize_sources(result.get("sources",[]))
    if status=="verified_archive_extracts":
        status=verify_archived_records(sources)
        if status!="verified_archive_extracts":sources=[]
    result["sources"]=sources
    if status not in {"verified_archive_extracts","no_matching_source"}:
        result.update(status="source_unavailable",summary="来源记录冲突或摘要/元数据不可核验；未计算金额。",historical_amount=None,formula=None)
        result["validity"]["snapshot_status"]=status
        for op in result.get("operations",[]):
            if op.get("operation") in {"归档条款检索","适用性与计算"}:op.update(status="blocked",detail="来源记录异常，未采用。")
    if result.get("historical_amount") is not None and status!="verified_archive_extracts":
        result.update(status="source_unavailable",summary="资质或金额所需证据不足，未计算金额。",historical_amount=None,formula=None)
    result["source_integrity"]={"status":status,"unique_sources":len(sources),"method":"local_pdf_sha256_and_excerpt_sha256","not_authenticated_signature":True}
    result["field_provenance"]=field_trace(result,facts)
    result["request"]={"question":question.strip(),"mode":mode,"facts":facts}
    result["audit_schema"]=AUDIT_SCHEMA
    result["audit_digest"]=envelope_digest(result)
    return result
def replay_audit(audit, evaluator, *, today=None):
    """Self-check AND recompute; hash alone cannot prove origin or truth."""
    def fail(code,explanation):
        return {"status":"UNKNOWN","reason":code,"explanation":explanation,"reproduced":False,"eligibility":"unknown","historical_amount":None}
    if not isinstance(audit,dict) or audit.get("audit_schema")!=AUDIT_SCHEMA:
        return fail("unsupported_audit_version","旧版或未知审计格式无法按本版本重放。")
    try:
        if len(canonical_json(audit))>160000:return fail("audit_too_large","证据包超出离线校验限制。")
        stated=audit.get("audit_digest","")
        if not isinstance(stated,str) or not re.fullmatch(r"[a-f0-9]{64}",stated) or not hmac.compare_digest(stated,envelope_digest(audit)):
            return fail("audit_digest_mismatch","证据包内容与声明摘要不一致。")
        if not isinstance(audit.get("validity"),dict) or not isinstance(audit.get("sources"),list) or any(not isinstance(s,dict) for s in audit["sources"]):
            return fail("invalid_audit","来源或有效性结构无效。")
        req=audit.get("request")
        if not isinstance(req,dict) or not isinstance(req.get("question"),str) or not req["question"].strip() or len(req["question"])>2048 or req.get("mode") not in {"estimate","documents"} or not isinstance(req.get("facts"),dict):
            return fail("invalid_request","原始输入字段或查询模式不完整。")
        if any(k not in FIELD_KEYS for k in req["facts"]):return fail("invalid_request","出现未知输入字段。")
        for k,v in req["facts"].items():
            if k=="purchase_amount":
                if type(v) not in {int,float}:return fail("invalid_request","成交价不是数字。")
            elif not isinstance(v,str) or len(v)>100:return fail("invalid_request","确认字段格式不正确。")
        when=date.fromisoformat(audit["assessed_on"])
        if when>(today or date.today()):return fail("future_replay_date","重放日期在未来。")
        fresh=evaluator(req["question"],req["mode"],req["facts"],as_of=when)
    except (ValueError,TypeError,KeyError,OverflowError):
        return fail("invalid_audit","证据包结构或可重放输入无效。")
    except Exception:
        return fail("replay_unavailable","本地审计来源或规则服务不可用。")
    if fresh.get("validity",{}).get("snapshot_sha256")!=audit.get("validity",{}).get("snapshot_sha256") or [(s.get("id"),s.get("source_sha256")) for s in fresh.get("sources",[])]!=[(s.get("id"),s.get("source_sha256")) for s in audit.get("sources",[])]:
        return fail("source_or_rule_revision_changed","本地规则版本/来源与原证据包不一致，不能重放旧结论。")
    if fresh.get("audit_digest")!=stated or canonical_json(fresh)!=canonical_json(audit):
        return fail("recomputation_mismatch","摘要可被重新制作，但按本地原文与规则重放的内容不一致。")
    return {"status":"REPRODUCED","reason":"recomputed_equal","reproduced":True,
            "explanation":"以本地相同规则、来源和输入重新计算，一致；不是数字签名或实际资格核验。",
            "evidence_id":fresh["evidence_id"],"audit_digest":stated,"eligibility":"unknown","historical_amount":fresh.get("historical_amount")}

