import pytest
from fastapi.testclient import TestClient
import app
import policy_provenance as prov
import policy_year_version as year

@pytest.fixture
def c():return TestClient(app.app)

def audit(d):
 a=d['selection']['version_audit'];assert a['current_policy_verified'] is False and a['eligibility']=='unknown';assert {s['source_id']:s['source_sha256'] for s in a['sources']}=={s['id']:s['source_sha256'] for s in d['sources']};return a

def test_no_year_and_current_only_have_historical_context(c):
 for q,state in [('冰箱补贴怎么办？','year_confirmation_required'),('2027年新买手机能领多少？','current_unknown')]:
  d=c.post('/api/answer',json={'question':q}).json();a=audit(d);assert a['state']==state and d['historical_amount'] is None;assert [(s['year'],s['role']) for s in a['sources']]==[(2026,'historical_context')]

def test_2025_reviewed_window_is_not_official_deadline(c):
 d=c.post('/api/answer',json={'question':'2025年济南家电补贴范围？'}).json();a=audit(d);assert a['state']=='historical_2025';assert a['sources'][0]['location']['kind']=='pdf_page';assert '年度官方截止未核验' in a['boundaries'][0]['note'];assert all('date' not in x for x in a['boundaries'])

def test_2026_deadline_and_old_order_are_distinct(c):
 d=c.post('/api/answer',json={'question':'2026年买的冰箱2027年1月15日前安装可以吗？'}).json();a=audit(d);assert a['requested_years']==[2026,2027] and a['source_years']==[2026];dates={x['kind']:x.get('date') for x in a['boundaries']};assert dates['voucher_invoice_cutoff']=='2026-12-31' and dates['old_order_fulfillment_cutoff']=='2027-01-15';assert all(x['year']==2026 for x in a['boundaries'])

@pytest.mark.parametrize('q,expected',[('2025年与2026年家电申领流程有什么区别？',['A4','V26-CLAIM','V26-DEADLINE']),('2025年与2026年手机申领流程差异？',['D4','V26-CLAIM','V26-DEADLINE'])])
def test_procedure_comparison_matches_same_object_real_sources(c,q,expected):
 d=c.post('/api/answer',json={'question':q}).json();a=audit(d);assert a['state']=='historical_comparison' and a['comparison']['dimension']=='procedure';assert [x['id'] for x in d['sources']]==expected;assert '爱山东' in d['summary'] and '2个自然日' in d['summary'] and '3次机会' in d['summary'];assert d['historical_amount'] is None;assert c.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='REPRODUCED'

def test_annual_deadline_compare_is_partial(c):
 d=c.post('/api/answer',json={'question':'2025年和2026年家电年度活动截止时间对比？'}).json();a=audit(d);assert a['state']=='partial_comparison' and a['comparison']['missing_years']==[2025];assert [s['id'] for s in d['sources']]==['V26-DEADLINE'];assert d['historical_amount'] is None and '不能当作官方活动截止' in d['summary']

def test_digital_boundary_and_unsupported_year_refuse(c):
 d=c.post('/api/answer',json={'question':'2026年手机成交价6000元能享受补贴吗？'}).json();a=audit(d);assert a['state']=='boundary_conflict' and a['conflicts'][0]['source_ids']==['V26-SCOPE','V26-END-SCOPE'];assert d['historical_amount'] is None
 d=c.post('/api/answer',json={'question':'2024年济南家电补贴范围是什么？'}).json();assert audit(d)['state']=='unsupported_year' and not d['sources'] and d['historical_amount'] is None

def test_estimate_exact_selected_sources_keep_original_audit_for_replay(c):
 q={'question':'按确认条件重新测算家电补贴','mode':'estimate','facts':{'product_category':'电冰箱','purchase_date':'2025-02-01','energy_level':'1级能效','purchase_amount':5000}};d=c.post('/api/answer',json=q).json();a=audit(d);assert {s['id'] for s in d['sources']}=={'A1','A2'};assert {s['id'] for s in d['evidence']['sources']}=={'A1','A2','A4'};assert d['historical_amount']==1000 and a['calculation_state']=='historical_estimate';assert c.post('/api/evidence/replay',json={'evidence':d['evidence']}).json()['status']=='REPRODUCED'

@pytest.mark.parametrize('target,q',[('REGISTRY','2026年家电用券截止时间？'),('ARCHIVE_PATH','2025年冰箱补贴范围？')])
def test_missing_source_does_not_create_audit_claim(c,target,q,tmp_path,monkeypatch):
 monkeypatch.setattr(year if target=='REGISTRY' else prov,target,tmp_path/'nonexistent');d=c.post('/api/answer',json={'question':q}).json();assert audit(d)['state']=='source_unavailable' and not d['sources'] and d['historical_amount'] is None


def test_2025_direct_annual_deadline_does_not_show_unrelated_scope(c):
 d=c.post('/api/answer',json={'question':'2025年济南家电年度活动最终截止是什么时候？','mode':'documents'}).json();assert d['selection']['decision']=='legacy_deadline_unknown' and audit(d)['state']=='unverified' and not d['sources'] and d['historical_amount'] is None;assert '官方年度活动最终截止' in d['summary']
