"""Official boundary regressions; all purchase facts synthetic and no current eligibility."""
import copy
from datetime import date
import pytest
from fastapi.testclient import TestClient
import app
import policy_boundary_supplement as supplement
from policy_provenance import public_appliance_estimate
from tools import SubsidyCalculator
P25='477efc0aa24d40912d309c0cfeb0ff47dfa025995afa348f406a31738ed35140'
N27='a6329700dee131674a7f7d12245062980c87b7477c21e791841918010b69509e'
N27PDF='16b54e925d805ff03aa38487cdbe72ebc866ff2dc1381405bd11ed9b9eee4a11'
@pytest.fixture
def client():return TestClient(app.app)
def facts(d):return {'product_category':'电冰箱','purchase_date':d,'energy_level':'1级能效','purchase_amount':5000}
def query(c,question,fx=None,mode='auto'):
 r=c.post('/api/answer',json={'question':question,'mode':mode,'facts':fx or {}});assert r.status_code==200;return r.json()
def assert_unknown(d):
 assert d['historical_amount'] is None and d['formula'] is None
 assert d['eligibility']['state']=='unknown' and d['validity']['current_policy_verified'] is False

def test_official_supplement_has_exact_pinned_primary_sources():
 reg=supplement.load_supplement();assert reg
 assert reg['records']['J25-PAUSE']['source_sha256']==P25 and reg['records']['J25-PAUSE']['published']=='2025-12-01'
 assert reg['records']['N27-NOTICE']['source_sha256']==N27 and reg['records']['N27-NOTICE']['issued']=='2026-12-28'
 assert reg['records']['N27-ATTACHMENT']['source_sha256']==N27PDF

@pytest.mark.parametrize('ymd,clock,expected',[('2025-12-03','23:59',1000),('2025-12-04','00:00',None)])
def test_exact_midnight_boundary_confirmed_date(client,ymd,clock,expected):
 d=client.post('/api/answer',json={'question':f'{ymd} {clock}实际购买冰箱，1级能效，优惠后成交5000元，历史补贴怎么算？','mode':'estimate','facts':facts(ymd)}).json()
 assert d['historical_amount']==expected
 if expected is None:
  assert d['selection']['decision']=='pause2025' and d['sources'][0]['source_sha256']==P25;assert_unknown(d)
 else:assert d['historical_amount']==1000 and d['eligibility']['state']=='unknown'

@pytest.mark.parametrize('day',['2025-12-04','2025-12-20','2025-12-31'])
def test_all_three_public_paths_block_late_estimate(client,day):
 fx=facts(day);q='按已确认条件重算家电补贴'
 d=query(client,q,fx,'estimate');assert_unknown(d);assert [s['id'] for s in d['sources']]==['P25-PAUSE']
 assert d['selection']['version_audit']['boundaries'][0]['date']=='2025-12-03 24:00'
 assert client.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='REPRODUCED'
 e=client.post('/api/evidence/query',json={'question':q,'mode':'estimate','facts':fx}).json();assert_unknown(e)
 assert e['validity']['snapshot_status']=='historical_suspension_unresolved' and e['validity']['boundary_source']['source_sha256']==P25
 assert client.post('/api/evidence/replay',json={'evidence':e}).json()['status']=='REPRODUCED'
 s=client.post('/api/service/appliance-estimate',json=fx).json();assert s['subsidy'] is None and s['eligible'] is None
 assert s['policy_provenance']['reason']=='historical_suspension_unresolved' and s['policy_provenance']['boundary_source']['source_sha256']==P25

def test_late_gate_never_calls_arithmetic(monkeypatch):
 calc=SubsidyCalculator()
 def fail(*args,**kwargs):raise AssertionError('calculator must not execute for suspended date')
 monkeypatch.setattr(calc,'calculate_appliance_subsidy',fail)
 d=public_appliance_estimate(calc,5000,'电冰箱','1级能效',date(2025,12,4));assert d['subsidy'] is None
 assert d['policy_provenance']['reason']=='historical_suspension_unresolved'

@pytest.mark.parametrize('question',['济南2025年家电和数码补贴什么时候暂停？','2025年12月3日领券，12月4日购买冰箱，旧资格能否核销？'])
def test_old_voucher_validity_not_final_closure_or_approval(client,question):
 d=query(client,question,{'purchase_date':'2025-12-04'} if '领券' in question else {},'documents');assert_unknown(d)
 assert d['sources'][0]['id']=='P25-PAUSE' and '有效期' in d['summary'] and '后续恢复' in d['summary']
 assert '核销记录' in d['next_step']

@pytest.mark.parametrize('confirmed,textdate',[('2025-12-03','2025年12月4日'),('2025-12-04','2025年12月3日')])
def test_conflicting_purchase_dates_do_not_compute(client,confirmed,textdate):
 d=query(client,f'{textdate}购买冰箱，1级能效5000元补贴多少？',facts(confirmed),'estimate');assert_unknown(d)
 assert 'purchase_date' in d['required_facts']

def test_national_2027_is_evidenced_context_not_local_eligibility(client):
 d=query(client,'2027年国家以旧换新政策支持哪些家电和数码范围？',{},'documents');assert_unknown(d)
 assert {s['id']:s['source_sha256'] for s in d['sources']}=={'N27-NOTICE':N27,'N27-ATTACHMENT':N27PDF}
 audit=d['selection']['version_audit'];assert audit['state']=='national_context' and all(s['role']=='national_context' and s['year']==2027 for s in audit['sources'])
 assert '济南地方待核实' in d['presentation']['title'] and '不判断个人资格' in d['summary']
 assert client.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='REPRODUCED'
 local=query(client,'2027年济南新买手机能领多少补贴？',{},'estimate');assert_unknown(local)
 assert local['selection']['version_audit']['state']=='current_unknown' and [s['id'] for s in local['sources']]==['V26-DEADLINE']

@pytest.mark.parametrize('tampered',[False,True])
def test_supplement_missing_or_tampered_fails_closed(client,monkeypatch,tmp_path,tampered):
 path=tmp_path/'missing-or-tampered.json'
 if tampered:path.write_text('{"schema":"policy-official-boundary-supplement/v1","fake":true}',encoding='utf8')
 monkeypatch.setattr(supplement,'SUPPLEMENT',path)
 for q in ('2025年家电补贴暂停后怎么办？','2027年国家以旧换新政策支持哪些家电和数码范围？'):
  d=query(client,q);assert_unknown(d);assert d['selection']['version_audit']['state']=='source_unavailable' and not d['sources']
 s=client.post('/api/service/appliance-estimate',json=facts('2025-12-04')).json();assert s['subsidy'] is None and s['policy_provenance']['reason']=='historical_suspension_source_unavailable'
 e=client.post('/api/evidence/query',json={'question':'按已确认条件重算家电补贴','mode':'estimate','facts':facts('2025-12-04')}).json();assert_unknown(e)
 assert e['validity']['snapshot_status']=='historical_suspension_source_unavailable' and 'boundary_source' not in e['validity']
 assert query(client,'按已确认条件重算家电补贴',facts('2025-12-03'),'estimate')['historical_amount']==1000

def test_tampered_supplement_audit_replay_rejected(client):
 d=query(client,'2025年家电补贴暂停后怎么办？')
 e=copy.deepcopy(d['evidence']);e['sources'][0]['excerpt']='synthetic mutation'
 assert client.post('/api/evidence/replay',json={'evidence':e}).json()['status']=='UNKNOWN'

def test_annual_final_deadline_still_unknown_and_years_not_mixed(client):
 d=query(client,'2025年和2026年家电年度活动截止时间对比？');assert_unknown(d)
 assert [s['id'] for s in d['sources']]==['V26-DEADLINE'] and d['selection']['version_audit']['state']=='partial_comparison'
 d=query(client,'2026年家电补贴怎么办？',facts('2025-12-04'),'estimate');assert_unknown(d)
 assert d['selection']['version_audit']['state']=='year_conflict' and not d['sources']


@pytest.mark.parametrize('stamp',['2025-12-03 24:00','2025-12-03 24:00:00','2025年12月3日24时','2025-12-03T24:00','2025-12-03 24:59'])
def test_end_of_day_clock_cannot_keep_dec3_estimate(client,stamp):
 q=stamp+'实际购买冰箱，1级能效，成交5000元，历史补贴怎么算？'
 for path in ('/api/answer','/api/evidence/query'):
  d=client.post(path,json={'question':q,'mode':'estimate','facts':facts('2025-12-03')}).json();assert_unknown(d)
  assert ('purchase_date' in d.get('required_facts',[]) or any(x.get('field')=='purchase_date' for x in d.get('follow_up',[])))

@pytest.mark.parametrize('stamp',['2025-12-03 24:00','2025-12-03 24:00:00','2025年12月3日24时','2025-12-03T24:00'])
def test_midnight_after_user_confirms_dec4_still_refuses(client,stamp):
 q=stamp+'实际购买冰箱，1级能效，成交5000元，历史补贴怎么算？'
 d=query(client,q,facts('2025-12-04'),'estimate');assert_unknown(d);assert d['selection']['decision']=='pause2025' and d['sources'][0]['id']=='P25-PAUSE'
 e=client.post('/api/evidence/query',json={'question':q,'mode':'estimate','facts':facts('2025-12-04')}).json();assert_unknown(e)
 assert e['validity']['snapshot_status']=='historical_suspension_unresolved'

def test_2359_stays_historical_and_service_date_only_contract(client):
 q='2025-12-03 23:59实际购买冰箱，1级能效，成交5000元，历史补贴怎么算？'
 for path in ('/api/answer','/api/evidence/query'):
  d=client.post(path,json={'question':q,'mode':'estimate','facts':facts('2025-12-03')}).json();assert d['historical_amount']==1000
 r=client.post('/api/service/appliance-estimate',json=facts('2025-12-03 24:00'));assert r.status_code==400
 assert client.post('/api/service/appliance-estimate',json=facts('2025-12-04')).json()['subsidy'] is None

def test_midnight_invoice_not_promoted_to_purchase(client):
 d=query(client,'2025-12-03 24:00开票，冰箱1级能效5000元能领多少？',{},'estimate');assert_unknown(d);assert 'purchase_date' in d['required_facts']


@pytest.mark.parametrize('q',['2025年12月4日家电补贴还有哪些资格可领？','2025年12月4日已领家电资格如何核销？','2025年12月4日手机资格如何领取？','2025-12-03 24:00已领家电资格如何核销？'])
def test_late_document_action_not_unsafe_old_claim_flow(client,q):
 d=query(client,q,{},'documents');assert_unknown(d);assert d['selection']['decision']=='pause2025' and [s['id'] for s in d['sources']]==['P25-PAUSE']
 assert not d['confirmed_facts'] and '有效期' in d['summary']
 e=client.post('/api/evidence/query',json={'question':q,'mode':'documents','facts':{}}).json();assert_unknown(e)
 assert e['status']=='unverified_rule' and not e['sources'] and e['validity']['boundary_source']['source_sha256']==P25
 assert '有效期' in e['summary'] and e['inputs']['purchase_date']['value'] is None
 assert client.post('/api/evidence/replay',json={'evidence':e}).json()['status']=='REPRODUCED'

@pytest.mark.parametrize('q',['2027年国家消费品以旧换新政策支持范围是什么？','2027年国家发改委财政部消费品以旧换新通知是什么？','2027年国家家庭清洁机器人购置政策有哪些？'])
def test_explicit_national_supported_scope_not_lost_before_domain_gate(client,q):
 d=query(client,q,{},'documents');assert_unknown(d);assert d['selection']['version_audit']['state']=='national_context'
 assert {x['id'] for x in d['sources']}=={'N27-NOTICE','N27-ATTACHMENT'}

def test_unrelated_national_question_not_given_consumer_policy(client):
 d=query(client,'2027年国家就业补贴能申请吗？',{},'documents');assert_unknown(d)
 assert not any(x['id'].startswith('N27-') for x in d['sources'])

def test_unrelated_2025_late_benefit_not_misrouted_to_appliance_pause(client):
 q='2025年12月4日人才就业补贴还有哪些资格可领？'
 for path in ('/api/answer','/api/evidence/query'):
  d=client.post(path,json={'question':q,'mode':'documents','facts':{}}).json();assert_unknown(d)
  assert not any(s['id']=='P25-PAUSE' for s in d['sources']) and 'boundary_source' not in d['validity']

@pytest.mark.parametrize('q',['2025年12月4日已领家电资格如何核销？','2025年12月4日家电补贴还有哪些资格可领？','2025年12月4日现在还能核销家电资格吗？'])
def test_legacy_explicit_estimate_mode_cannot_bypass_late_action_boundary(client,q):
 d=client.post('/api/evidence/query',json={'question':q,'mode':'estimate','facts':facts('2025-12-03')}).json();assert_unknown(d)
 assert d['validity']['boundary_source']['source_sha256']==P25 and '有效期' in d['summary']
 normal=client.post('/api/evidence/query',json={'question':'按已确认条件重算家电补贴','mode':'estimate','facts':facts('2025-12-03')}).json();assert normal['historical_amount']==1000


@pytest.mark.parametrize('q',[
 '2025/12/04家电补贴还有哪些资格可领？',
 '2025年12月4日家电补贴还能申领吗？',
 '2025年12月4日冰箱补贴怎么办理？',
 '2025-12-04家电补贴怎么领取？',
 '2025年12月4日家电补贴还能申请吗？',
])
def test_explicit_late_action_date_and_natural_verbs_protect_all_modes(client,q):
 for mode in ('documents','estimate'):
  fx={} if mode=='documents' else facts('2025-12-03')
  d=query(client,q,fx,mode);assert_unknown(d)
  assert d['selection']['decision']=='pause2025' and [s['id'] for s in d['sources']]==['P25-PAUSE']
  assert '有效期' in d['summary'] and d['validity']['current_policy_verified'] is False
  e=client.post('/api/evidence/query',json={'question':q,'mode':mode,'facts':fx}).json();assert_unknown(e)
  assert e['validity']['boundary_source']['source_sha256']==P25 and '有效期' in e['summary']
  assert not e['sources']
  if not fx:assert e['inputs']['purchase_date']['value'] is None

def test_dated_action_does_not_change_before_pause_or_current_other_year(client):
 before=query(client,'2025年12月3日冰箱补贴怎么办理？',{},'documents');assert_unknown(before)
 assert not any(s['id']=='P25-PAUSE' for s in before['sources'])
 current=query(client,'2027年济南家电补贴还能申请吗？',{},'documents');assert_unknown(current)
 assert current['selection']['version_audit']['state']=='current_unknown'
