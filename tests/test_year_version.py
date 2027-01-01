import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'source'),str(ROOT)]
import app as main
import policy_year_version as v
from policy_audit import envelope_digest
CASES=[
('适用年份待确认：冰箱补贴范围？','ambiguous',[],'unverified_answer'),
('适用年份待确认：手机能领多少？','ambiguous',[],'unverified_answer'),
('2026 济南家电补贴办理流程是什么？','claim',['V26-CLAIM','V26-DEADLINE'],'archive_only'),
('2026年济南家电补贴办理流程是什么？','claim',['V26-CLAIM','V26-DEADLINE'],'archive_only'),
('2026年智能眼镜补贴范围有哪些？','scope',['V26-SCOPE','V26-END-SCOPE'],'archive_only'),
('2026年度家电领券什么时候截止？','deadline',['V26-DEADLINE'],'archive_only'),
('2026年冰箱发票最迟什么时候开？','invoice',['V26-INVOICE','V26-DEADLINE'],'archive_only'),
('2026年买的冰箱2027年1月15日前安装可以吗？','delivery',['V26-DEADLINE','V26-DELIVERY'],'archive_only'),
('2026年买的家电现在还能送货吗？','delivery',['V26-DEADLINE','V26-DELIVERY'],'archive_only'),
('2027年新买手机还能领补贴吗？','current',['V26-DEADLINE'],'unverified_answer'),
('2026年活动现在还能领券吗？','current',['V26-DEADLINE'],'unverified_answer'),
('2026年智能眼镜6,000元能领补贴吗？','threshold',['V26-SCOPE','V26-END-SCOPE'],'unverified_answer'),
('2026年手机六千元能享受补贴吗？','threshold',['V26-SCOPE','V26-END-SCOPE'],'unverified_answer'),
('2026年购手机，价格6000元能领吗？','threshold',['V26-SCOPE','V26-END-SCOPE'],'unverified_answer'),
('2026年和2027年买家电补贴相同吗？','ambiguous',[],'unverified_answer'),
('2025年2026年家电哪个适用？','ambiguous',[],'unverified_answer'),
('2025年与2026年家电数码范围有什么区别？','compare',['A1','D1','V26-SCOPE','V26-END-SCOPE','V26-DEADLINE'],'archive_only'),
('2025年与2026年补贴金额比较？','ambiguous',[],'unverified_answer'),
('2026年买家电2027年新购冰箱如何申请？','ambiguous',[],'unverified_answer'),
('2026年2月1日购买冰箱1级能效5000元能领多少钱？','amount',['V26-SCOPE','V26-DEADLINE'],'unverified_answer'),
]
@pytest.fixture(params=[main.app],ids=['public_app'])
def client(request):return TestClient(request.param)
@pytest.mark.parametrize('q,decision,ids,status',CASES)
def test_version_answer(client,q,decision,ids,status):
 r=client.post('/api/answer',json={'question':q});assert r.status_code==200;d=r.json();assert d['selection']['decision']==decision and d['status']==status;assert [s['id'] for s in d['sources']]==ids;assert d['historical_amount'] is None and d['formula'] is None and d['required_facts']==[] and d['eligibility']['state']=='unknown' and not d['validity']['current_policy_verified'];assert all(s.get('source_url','https://PDF').startswith('https://') for s in d['sources']);e=client.post('/api/evidence/replay',json={'evidence':d['evidence']});assert e.json()['status']=='REPRODUCED'
@pytest.mark.parametrize('path',['missing','modified'])
def test_registry_missing_tamper(client,monkeypatch,tmp_path,path):
 f=tmp_path/'registry.json';monkeypatch.setattr(v,'REGISTRY',f)
 if path=='modified':f.write_text('{}')
 d=client.post('/api/answer',json={'question':'2026年家电补贴什么时候截止？'}).json();assert d['selection']['decision']=='registry_invalid' and not d['sources'] and d['historical_amount'] is None;assert client.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='UNKNOWN'
def test_recomputed_hash_does_not_forge_version(client):
 d=client.post('/api/answer',json={'question':'2026年家电补贴什么时候截止？'}).json();d['evidence']['sources'][0]['excerpt']='2027年仍可领取';d['evidence']['audit_digest']=envelope_digest(d['evidence']);assert client.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='UNKNOWN'
def test_confirmed_2026_amount_still_unknown(client):
 d=client.post('/api/answer',json={'question':'请按确认条件重新测算家电补贴','mode':'estimate','facts':{'product_category':'电冰箱','purchase_date':'2026-02-01','energy_level':'1级能效','purchase_amount':5000}}).json();assert d['selection']['decision']=='amount' and d['historical_amount'] is None;assert d['confirmed_facts']=={}
def test_2025_amount_unchanged(client):
 d=client.post('/api/answer',json={'question':'请按确认条件重新测算家电补贴','mode':'estimate','facts':{'product_category':'电冰箱','purchase_date':'2025-02-01','energy_level':'1级能效','purchase_amount':5000}}).json();assert d['historical_amount']==1000 and d['formula']['source_id']=='A2'
