import os,sqlite3
import pytest
import policy_online_assisted as assisted

@pytest.fixture
def configured(tmp_path,monkeypatch):
    monkeypatch.setattr(assisted,'LEDGER',tmp_path/'status-only.sqlite')
    monkeypatch.setenv('POLICY_ASSISTED_ENABLED','1')
    monkeypatch.setenv('POLICY_ASSISTED_TRANSPORT','mock')
    monkeypatch.setenv('POLICY_ASSISTED_REAL_ENABLED','0')
    monkeypatch.setenv('POLICY_ASSISTED_BUDGET_MICROYUAN','102400')
    return assisted.LEDGER


def test_configuration_status_never_consults_keys_or_provider(configured,monkeypatch):
    class GuardedEnvironment:
        def get(self,key,default=None):
            assert key not in ('DASHSCOPE_API_KEY','POLICY_ASSISTED_API_KEY')
            return actual.get(key,default)
    actual=os.environ
    monkeypatch.setattr(assisted,'provider',lambda *_:pytest.fail('provider must not be called'))
    with monkeypatch.context() as ctx:
        ctx.setattr(assisted.os,'environ',GuardedEnvironment())
        out=assisted.local_status()
        assert out=={'state':'mock_ready','transport':'mock','external_connection_verified':False,'confirmation_required':True,'budget_limit_micro_yuan':102400,'ledger_state':'available'}
    assert not configured.exists()
    monkeypatch.setenv('POLICY_ASSISTED_TRANSPORT','official')
    assert assisted.local_status()['state']=='invalid_config'
    monkeypatch.setenv('POLICY_ASSISTED_REAL_ENABLED','1')
    out=assisted.local_status();assert out['state']=='official_configured_unverified' and not out['external_connection_verified']
    monkeypatch.setenv('POLICY_ASSISTED_ENABLED','0');assert assisted.local_status()['state']=='disabled'
    assert not configured.exists()


def test_health_read_only_status_detects_real_unsettled_and_corrupt(configured,monkeypatch):
    assert assisted._admit('synthetic-ticket','0'*64) is None
    before=configured.read_bytes();assert assisted.local_status()['ledger_state']=='pending_settlement';assert configured.read_bytes()==before
    configured.write_bytes(b'corrupt synthetic ledger');before=configured.read_bytes();assert assisted.local_status()['ledger_state']=='ledger_unavailable';assert configured.read_bytes()==before


def test_health_status_detects_budget_and_stop(configured,monkeypatch):
    monkeypatch.setenv('POLICY_ASSISTED_BUDGET_MICROYUAN',str(assisted.RESERVE_MICROYUAN))
    assert assisted._admit('synthetic-ticket','0'*64) is None
    assisted._finish('synthetic-ticket','mock_verified',344)
    before=configured.read_bytes();assert assisted.local_status()['ledger_state']=='budget';assert configured.read_bytes()==before
    with sqlite3.connect(configured) as db:db.execute('INSERT INTO stop VALUES(?)',('synthetic stop',))
    assert assisted.local_status()['ledger_state']=='stopped'


def test_actual_health_has_explicit_state_and_no_side_effect(configured,monkeypatch):
    import app
    from fastapi.testclient import TestClient
    monkeypatch.setattr(app,'AGENT_MODE','online_assisted')
    with TestClient(app.app) as c:
        r=c.get('/api/health');assert r.status_code==200; a=r.json()['assistance'];assert a['state']=='mock_ready' and a['ledger_state']=='available' and not a['external_connection_verified']
    assert not configured.exists()


def test_expired_unused_ticket_distinct_from_missing_or_consumed(configured,monkeypatch):
    from product_answer_api import ProductAnswerRequest,build_product_answer
    q=ProductAnswerRequest(question="2025\u5e74\u5bb6\u7535\u8865\u8d34\u529e\u7406\u6d41\u7a0b\u662f\u4ec0\u4e48\uff1f")
    now=[100.0];monkeypatch.setattr(assisted.time,'monotonic',lambda:now[0]);assisted._previews.clear()
    p=assisted.preview(q,build_product_answer(q));now[0]+=assisted.TTL_SECONDS+1
    def forbidden(*args):pytest.fail('transport must not run')
    assert assisted.confirm(p['ticket'],p['digest'],transport=forbidden)['code']=='preview_expired_unused'
    assert assisted.confirm(p['ticket'],p['digest'],transport=forbidden)['code']=='preview_expired'
    assert not configured.exists()
