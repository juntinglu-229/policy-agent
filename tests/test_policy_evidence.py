"""Evidence desk contract, all synthetic questions and verified local archive only."""
import asyncio
import json
from datetime import date
from pathlib import Path
import pytest
import httpx
import app
import policy_evidence as e
import policy_provenance as p

GOOD="2025年2月1日购买电冰箱，1级能效，5000元，补贴多少？"
FACTS={"product_category":"电冰箱","purchase_date":"2025-02-01","energy_level":"1级能效","purchase_amount":5000}
def ask(q=GOOD,mode="estimate",facts=None):
    return e.answer_evidence(q,mode,facts,as_of=date(2027,1,1))
def denied(result,status):
    assert result["status"]==status and result["historical_amount"] is None
    assert result["formula"] is None and result["eligibility"]["state"]=="unknown"
    assert result["validity"]["current_policy_verified"] is False
def test_valid_evidence_amount():
    r=ask()
    assert r["status"]=="historical_estimate" and r["historical_amount"]==1000
    assert r["eligibility"]["state"]=="unknown"
    assert r["formula"]["nominal_rate"]==0.2 and r["formula"]["uncapped"]==1000
    assert r["formula"]["source_id"]=="A2"
    assert r["validity"]["current_policy_verified"] is False
def test_real_capped_formula():
    r=ask(GOOD.replace("5000元","20000元"))
    assert r["historical_amount"]==2000 and r["formula"]["uncapped"]==4000
def test_all_sources_are_real_excerpts():
    import pymupdf as fitz
    r=ask()
    with fitz.open(p.ARCHIVE_PATH) as pdf:
        for s in r["sources"]:
            assert s["source_sha256"]==p.ARCHIVE_SHA
            assert s["excerpt"] in e._normalize(pdf[s["page"]-1].get_text())
            assert s["reference"]=="济商务字〔2025〕5号"
            assert s["published"]=="2025-01-20"
    assert {"A1","A2","A4"} <= {x["id"] for x in r["sources"]}
def test_missing_fields_never_assumed():
    r=ask("我想买一台5000元的冰箱，能补贴多少？")
    denied(r,"missing_facts")
    assert {x["field"] for x in r["follow_up"]}=={"purchase_date","energy_level"}
def test_conflicting_category_and_amount():
    r=ask("2025年2月1日购买冰箱或空调，1级能效，3000元或5000元，补贴多少？")
    denied(r,"conflicting_facts")
    assert {x["field"] for x in r["follow_up"] if x["state"]=="conflict"}=={"product_category","purchase_amount"}
def test_explicit_corrected_facts():
    r=ask("按我确认的单件家电事实核验历史归档",facts=FACTS)
    assert r["historical_amount"]==1000
def test_fc_text_amount_conflict():
    r=ask(GOOD,facts={**FACTS,"purchase_amount":3000})
    denied(r,"conflicting_facts")
    assert r["inputs"]["purchase_amount"]["state"]=="conflict"
def test_energy_conflict():
    denied(ask(GOOD.replace("1级能效","1级能效或2级能效")),"conflicting_facts")
@pytest.mark.parametrize("year",[2024,2026,2027])
def test_period_outside(year):
    denied(ask(GOOD.replace("2025年",f"{year}年")),"outside_verified_period")
def test_earlier_than_archive():
    denied(ask(GOOD.replace("2月1日","1月19日")),"outside_verified_period")
def test_doc_retrieval():
    r=ask("济南市家电补贴资格如何领取？","documents")
    denied(r,"archive_only")
    assert r["sources"][0]["id"]=="A4" and "资格领取" in r["sources"][0]["excerpt"]
def test_unsupported_document_topic():
    denied(ask("汽车补贴如何申请？","documents"),"no_relevant_archive")
def test_mixed_scope_refused():
    denied(ask(GOOD+"另外手机也要一起买"),"no_relevant_archive")
def test_generic_no_archive():
    denied(ask("我的税怎么报"),"no_relevant_archive")
def test_tampered_archive_never_cited(monkeypatch,tmp_path):
    f=tmp_path/"tampered.pdf";f.write_bytes(b"not an archive");monkeypatch.setattr(p,"ARCHIVE_PATH",f)
    r=ask();denied(r,"source_unavailable");assert r["sources"]==[]
def test_unreviewed_version(monkeypatch,tmp_path):
    f=tmp_path/"rules.json";f.write_bytes(p.RULES_PATH.read_bytes()+b" ")
    monkeypatch.setattr(p,"RULES_PATH",f)
    r=ask();denied(r,"source_unavailable");assert r["validity"]["snapshot_status"]=="unreviewed_revision"
def test_overlapping_rule_conflict(monkeypatch,tmp_path):
    obj=json.loads(p.RULES_PATH.read_bytes());obj["rules"]["济南自主家电品类"]["categories"].append("电冰箱")
    f=tmp_path/"rules.json";f.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8");monkeypatch.setattr(p,"RULES_PATH",f)
    r=ask();denied(r,"source_unavailable");assert r["validity"]["snapshot_status"]=="conflicting_rule_groups"
def test_synthetic_export_reproducible():
    r=ask();r2=ask()
    assert r["evidence_id"]==r2["evidence_id"] and len(r["evidence_id"])==24
    assert r["schema"]==e.SCHEMA and len(r["operations"])==5
    json.dumps(r,ensure_ascii=False,allow_nan=False)
def test_asgi_contract_and_validation():
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),base_url="http://synthetic.invalid") as c:
            r=await c.post("/api/evidence/query",json={"question":GOOD,"mode":"estimate"})
            assert r.status_code==200 and r.json()["historical_amount"]==1000
            r=await c.post("/api/evidence/query",json={"question":"汽车补贴如何申请","mode":"documents"})
            assert r.status_code==200 and r.json()["historical_amount"] is None
            for bad in ({"question":""},{"question":"x","mode":"unsafe"},{"question":"x","facts":{"purchase_amount":True}},{"question":"x"*2049}):
                r=await c.post("/api/evidence/query",json=bad);assert r.status_code==422
            r=await c.post("/api/evidence/query",json={"question":"  "});assert r.status_code==400
    asyncio.run(run())


def test_digital_document_topic_retrieval():
    r=ask("济南市手机购新补贴的申请资格如何领取？","documents")
    denied(r,"archive_only")
    assert r["sources"][0]["id"]=="D4"
    assert all(x["reference"]=="济商务字〔2025〕6号" and x["published"]=="2025-01-23" and x["source_sha256"]==e.DIGITAL_SHA for x in r["sources"])
def test_digital_calculation_still_refused():
    denied(ask("2025年2月1日购买手机，5000元，能补贴多少？"),"no_relevant_archive")
def test_digital_source_excerpt_provenance():
    import pymupdf as fitz,re
    r=ask("手机购新补贴标准和价格上限是多少？","documents")
    with fitz.open(e.DIGITAL_ARCHIVE_PATH) as pdf:
        for x in r["sources"]:
            text="".join(e._normalize(pdf[i-1].get_text()) for i in range(x["page"],x["page_end"]+1))
            assert x["excerpt"] in re.sub(r"—\d+—","",text)
    assert any(x["id"]=="D2" for x in r["sources"])
def test_digital_hash_mismatch_refuses(monkeypatch,tmp_path):
    f=tmp_path/"digital.pdf";f.write_bytes(b"changed");monkeypatch.setattr(e,"DIGITAL_ARCHIVE_PATH",f)
    denied(ask("手机补贴资格如何领取？","documents"),"source_unavailable")

