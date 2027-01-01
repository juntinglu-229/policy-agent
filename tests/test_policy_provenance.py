"""Synthetic tests + checked local archive; no live policy or applicant assertions."""
import asyncio
import json
from datetime import date
from pathlib import Path
import pytest
import app
import policy_provenance as p
from tools import SubsidyCalculator
from importlib import import_module
tn=import_module("nodes.tool_node")

AS_OF=date(2027,1,1)
BASE={"purchase_amount":5000,"category":"电冰箱","energy_level":"1级能效","purchase_date":"2025-02-01"}
Q="2025年2月1日购买电冰箱，1级能效，5000元，按历史政策估算。"
PARAMS={"purchase_amount":5000,"product_type":"家电","product_category":"电冰箱","energy_level":"1级能效","purchase_date":"2025-02-01"}

def estimate(**kwargs):
    return p.public_appliance_estimate(SubsidyCalculator(),**{**BASE,**kwargs},as_of=AS_OF)
def denied(r,reason=None):
    assert r["subsidy"] is None and r["eligible"] is None
    assert r["kind"]=="historical_rule_unavailable" and r["policy_provenance"]["status"]=="unavailable"
    if reason: assert r["policy_provenance"]["reason"]==reason

def test_exact_version_and_archive():
    s=p.read_approved_snapshot(SubsidyCalculator(),as_of=AS_OF)
    assert s.ok and s.digest==p.APPROVED_SNAPSHOT_SHA
def test_historical_amount_no_personal_qualification():
    r=estimate()
    assert r["subsidy"]==1000 and r["eligible"] is None
    assert r["policy_provenance"]["source_sha256"]==p.ARCHIVE_SHA
    assert r["policy_provenance"]["source_pages"]==[3,4]
    assert "不代表当前政策" in r["calculation"]
def test_historical_tier2():
    assert estimate(energy_level="2级能效")["subsidy"]==750
def test_historical_cap():
    assert estimate(purchase_amount=20000)["subsidy"]==2000
@pytest.mark.parametrize("when",["2025-01-19","2026-12-31","2024-12-31"])
def test_unreviewed_dates(when):
    denied(estimate(purchase_date=when),"no_reviewed_archive_for_date")
@pytest.mark.parametrize("when",["2027-01-01","2090-01-01"])
def test_current_future_dates(when):
    denied(estimate(purchase_date=when),"current_or_future_date_unverified")
@pytest.mark.parametrize("when",[None,"2025-2-1","2025-02-30"])
def test_missing_invalid_date(when):
    denied(estimate(purchase_date=when),"missing_or_invalid_purchase_date")
def test_document_publication_boundary():
    assert estimate(purchase_date="2025-01-20")["subsidy"]==1000
def test_unverified_minimum():
    denied(estimate(purchase_amount=100),"unverified_minimum_purchase")
def test_unlabeled():
    denied(estimate(energy_level="无能效"),"unverified_category_or_tier")
def test_unknown_category():
    denied(estimate(category="非已核验小家电"),"no_reviewed_matching_rule")
@pytest.mark.parametrize("amount",[True,0,-1,float("inf"),float("nan"),10**1000])
def test_invalid_amount(amount):
    denied(estimate(purchase_amount=amount),"invalid_purchase_amount")
def test_archive_absent(monkeypatch,tmp_path):
    monkeypatch.setattr(p,"ARCHIVE_PATH",tmp_path/"absent.pdf")
    denied(estimate(),"missing_archive")
def test_archive_changed(monkeypatch,tmp_path):
    f=tmp_path/"archive.pdf"; f.write_bytes(b"not the approved archive")
    monkeypatch.setattr(p,"ARCHIVE_PATH",f)
    denied(estimate(),"archive_digest_mismatch")
def test_missing_rules(monkeypatch,tmp_path):
    monkeypatch.setattr(p,"RULES_PATH",tmp_path/"absent.json")
    denied(estimate(),"missing_rule_file")
def test_rules_revision_changed(monkeypatch,tmp_path):
    f=tmp_path/"changed.json"; f.write_bytes(p.RULES_PATH.read_bytes()+b"\n")
    monkeypatch.setattr(p,"RULES_PATH",f)
    denied(estimate(),"unreviewed_revision")
def test_runtime_fallback_mismatch():
    c=SubsidyCalculator(); c.rules={}
    denied(p.public_appliance_estimate(c,**BASE,as_of=AS_OF),"runtime_revision_mismatch")
def test_unsupported_schema():
    d=json.loads(p.RULES_PATH.read_bytes()); d["schema_version"]="99"
    assert p.validate_snapshot(json.dumps(d).encode(),as_of=AS_OF).code=="unsupported_schema"
def test_duplicate_json_keys():
    assert p.validate_snapshot(b'{"schema_version":"2.0","schema_version":"2.0"}',as_of=AS_OF).code=="invalid_json"
def test_invalid_revision_date():
    d=json.loads(p.RULES_PATH.read_bytes()); d["updated_at"]="2099-01-01"
    assert p.validate_snapshot(json.dumps(d).encode(),as_of=AS_OF).code=="invalid_revision_date"
def test_missing_rule_source():
    d=json.loads(p.RULES_PATH.read_bytes());d["rules"]["历史家电规则"]["source"]=""
    assert p.validate_snapshot(json.dumps(d).encode(),as_of=AS_OF).code=="missing_source"
def test_overlap_same_category():
    d=json.loads(p.RULES_PATH.read_bytes());d["rules"]["济南自主家电品类"]["categories"].append("电冰箱")
    assert p.validate_snapshot(json.dumps(d).encode(),as_of=AS_OF).code=="conflicting_rule_groups"
def test_reversed_rule_date():
    d=json.loads(p.RULES_PATH.read_bytes());d["rules"]["历史家电规则"]["effective_to"]="2020-01-01"
    assert p.validate_snapshot(json.dumps(d).encode(),as_of=AS_OF).code=="invalid_rule_dates"
def test_invalid_rate():
    d=json.loads(p.RULES_PATH.read_bytes());d["rules"]["历史家电规则"]["tiers"]["1级能效"]=1.5
    assert p.validate_snapshot(json.dumps(d).encode(),as_of=AS_OF).code=="invalid_rate"
def test_public_api_historical_estimate():
    request=app.ApplianceEstimateRequest(product_category="电冰箱",purchase_amount=5000,energy_level="1级能效",purchase_date="2025-02-01")
    r=asyncio.run(app.appliance_service_estimate(request))
    assert r["subsidy"]==1000 and r["eligible"] is None and r["policy_provenance"]["status"]=="reviewed_historical_estimate"
def test_public_api_unverified_rule():
    request=app.ApplianceEstimateRequest(product_category="电冰箱",purchase_amount=5000,energy_level="1级能效",purchase_date="2026-12-31")
    r=asyncio.run(app.appliance_service_estimate(request))
    assert r["subsidy"] is None and r["eligible"] is None and r["policy_provenance"]["status"]=="unavailable"
def test_tool_fc_historical_estimate():
    r=tn._execute_tool("calculate_subsidy",PARAMS,Q)
    assert r["subsidy"]==1000 and r["eligible"] is None and r["policy_provenance"]["status"]=="reviewed_historical_estimate"
def test_tool_regex_historical_estimate():
    _,r=tn._regex_fallback(Q,"CALCULATION")
    assert r["subsidy"]==1000 and r["eligible"] is None
def test_tool_digital_fc_refuses():
    denied(tn._execute_tool("calculate_subsidy",{"product_type":"手机","purchase_amount":5000},"手机5000元"))
def test_tool_digital_regex_refuses():
    _,r=tn._regex_fallback("手机5000元","CALCULATION")
    denied(r)
def test_tool_recommend_fc_refuses():
    denied(tn._execute_tool("recommend_plan",{"budget":10000},"预算10000"))
def test_tool_recommend_regex_refuses():
    _,r=tn._regex_fallback("预算10000元","RECOMMENDATION")
    denied(r)
def test_tool_controlled_routing_on_invalid_archive(monkeypatch,tmp_path):
    monkeypatch.setattr(p,"ARCHIVE_PATH",tmp_path/"absent.pdf")
    monkeypatch.setattr(tn,"_call_function_calling",lambda *_:(PARAMS,"calculate_subsidy"))
    state={"question":Q,"intent_type":"CALCULATION","node_path":[]}
    r=tn.tool_node(state)
    assert r["tool_success"] is True and r["confidence"]==0 and r["tool_result"]["subsidy"] is None
    assert "未作当前政策" in r["answer"]


def test_historical_route_has_no_llm_regeneration(monkeypatch):
    from agent_graph import route_after_tool
    monkeypatch.setattr(tn,"_call_function_calling",lambda *_:(PARAMS,"calculate_subsidy"))
    r=tn.tool_node({"question":Q,"intent_type":"CALCULATION","node_path":[]})
    assert r["tool_result"]["subsidy"]==1000 and r["tool_result"]["eligible"] is None
    assert route_after_tool(r)=="format"
    assert "1000" in r["answer"] and "实际资格尚未核验" in r["answer"]
def test_double_failure_no_rag(monkeypatch):
    from agent_graph import route_after_tool
    def boom(*args): raise RuntimeError("synthetic failure")
    monkeypatch.setattr(tn,"_call_function_calling",boom)
    monkeypatch.setattr(tn,"_regex_fallback",boom)
    r=tn.tool_node({"question":Q,"intent_type":"CALCULATION","node_path":[]})
    denied(r["tool_result"],"tool_execution_unverified")
    assert route_after_tool(r)=="format"


def test_asgi_http_historical_and_unknown():
    import httpx
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),base_url="http://synthetic.invalid") as client:
            for when,expected in (("2025-02-01",1000),("2026-12-31",None),("2027-01-01",None)):
                payload={"product_category":"电冰箱","purchase_amount":5000,"energy_level":"1级能效","purchase_date":when}
                r=await client.post("/api/service/appliance-estimate",json=payload)
                assert r.status_code==200
                body=r.json()
                assert body["subsidy"]==expected and body["eligible"] is None
                assert body["policy_provenance"]["status"]==("reviewed_historical_estimate" if expected else "unavailable")
    asyncio.run(exercise())

