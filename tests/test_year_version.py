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

def test_first_use_without_year_requires_real_date(client):
 d=client.post('/api/answer',json={'question':'冰箱补贴怎么办？'}).json()
 assert d['selection']['decision']=='year_missing' and d['status']=='unverified_answer'
 assert d['required_facts']==['purchase_date'] and d['historical_amount'] is None
 assert '2027' in d['summary'] and '2025' in d['summary']
 assert client.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='REPRODUCED'

def test_confirmed_date_routes_without_year_in_question(client):
 q='冰箱补贴办理流程是什么？'
 old=client.post('/api/answer',json={'question':q,'mode':'documents','facts':{'purchase_date':'2025-02-01'}}).json()
 new=client.post('/api/answer',json={'question':q,'mode':'documents','facts':{'purchase_date':'2026-02-01'}}).json()
 current=client.post('/api/answer',json={'question':q,'mode':'documents','facts':{'purchase_date':'2027-02-01'}}).json()
 assert old['selection']['kind']!='versioned_policy' and old['historical_amount'] is None
 assert new['selection']['decision']=='claim' and new['historical_amount'] is None
 assert current['selection']['decision']=='current' and current['historical_amount'] is None

def test_current_question_with_historical_year_does_not_reuse_old_rule(client):
 d=client.post('/api/answer',json={'question':'2025年买的冰箱现在还能领补贴吗？'}).json()
 assert d['selection']['decision']=='current' and d['historical_amount'] is None

def test_invalid_confirmed_date_cannot_choose_policy_year(client):
 d=client.post('/api/answer',json={'question':'冰箱补贴怎么办？','facts':{'purchase_date':'2025-13-45'}}).json()
 assert d['selection']['decision']=='year_missing' and d['historical_amount'] is None and d['required_facts']==['purchase_date']


def test_historical_library_explicit_queries_preserve_main_gate(client):
 old=['家电补贴范围','家电补贴标准','家电补贴办理流程','数码补贴范围','数码补贴标准','数码补贴办理流程','家电补贴资格如何核销','数码补贴资格如何核销','家电交旧回收要求','家电销售发票要求','数码销售发票要求','数码拆封激活要求']
 expected={'A1','A2','A4','A5','A6','A7F','D1','D2','D4','D5','D6A','D6F'};ids=set()
 for q in old:
  d=client.post('/api/answer',json={'question':'2025年'+q,'mode':'documents','facts':{}}).json();assert d['status']=='archive_only' and d['historical_amount'] is None;ids.update(s['id'] for s in d['sources'])
 assert ids==expected
 ids=set()
 for q in ['家电数码补贴范围','家电补贴办理流程','家电活动什么时候截止','家电发票要求','家电送货安装期限']:
  d=client.post('/api/answer',json={'question':'2026年'+q,'mode':'documents','facts':{}}).json();assert d['historical_amount'] is None;ids.update(s['id'] for s in d['sources'])
 assert ids=={'V26-SCOPE','V26-END-SCOPE','V26-CLAIM','V26-DEADLINE','V26-INVOICE','V26-DELIVERY'}
 d=client.post('/api/answer',json={'question':'家电补贴范围','mode':'documents','facts':{}}).json();assert d['selection']['decision']=='year_missing' and d['historical_amount'] is None
