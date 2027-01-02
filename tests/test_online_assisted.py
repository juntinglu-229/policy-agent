"""Synthetic local-only assisted mode tests; no provider credentials or network."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app
import policy_online_assisted as assisted
from product_answer_api import ProductAnswerRequest, build_product_answer


@pytest.fixture
def configured(monkeypatch, tmp_path):
    monkeypatch.setattr(assisted, 'LEDGER', tmp_path / 'assisted.sqlite')
    monkeypatch.setattr(app, 'AGENT_MODE', 'online_assisted')
    monkeypatch.setenv('POLICY_ASSISTED_ENABLED', '1')
    monkeypatch.setenv('POLICY_ASSISTED_TRANSPORT', 'mock')
    monkeypatch.setenv('POLICY_ASSISTED_BUDGET_MICROYUAN', '102400')
    monkeypatch.delenv('POLICY_ASSISTED_REAL_ENABLED', raising=False)
    monkeypatch.delenv('POLICY_ASSISTED_API_KEY', raising=False)
    assisted._previews.clear()
    return TestClient(app.app)


def request(question='2025年家电补贴办理流程是什么？'):
    q = ProductAnswerRequest(question=question)
    return q, build_product_answer(q)


def test_disabled_and_sensitive_questions_never_create_ticket(configured, monkeypatch):
    q, result = request()
    monkeypatch.setenv('POLICY_ASSISTED_ENABLED', '0')
    assert assisted.preview(q, result)['code'] == 'not_configured'
    monkeypatch.setenv('POLICY_ASSISTED_ENABLED', '1')
    for text in ('我叫张三，2025年家电补贴怎么办？', '我的电话13800138000，补贴怎么领？',
                 '身份证370102199001011234家电补贴', 'sk-1234567890123456 家电补贴'):
        q, result = request(text)
        assert assisted.preview(q, result)['code'] == 'privacy_scope'
    assert not assisted._previews and not assisted.LEDGER.exists()


def test_official_transport_requires_separate_enable_flag(configured, monkeypatch):
    monkeypatch.setenv('POLICY_ASSISTED_TRANSPORT', 'official')
    q, result = request()
    assert assisted.preview(q, result)['code'] == 'not_configured'
    assert not assisted._previews and not assisted.LEDGER.exists()


def test_pending_previews_are_bounded(configured):
    q, result = request()
    first = assisted.preview(q, result)
    for _ in range(assisted.MAX_PENDING):
        assisted.preview(q, result)
    assert len(assisted._previews) == assisted.MAX_PENDING
    assert assisted.confirm(first['ticket'], first['digest'])['code'] == 'preview_expired'
    assert not assisted.LEDGER.exists()


def test_oversized_payload_never_creates_ticket(configured):
    q, result = request()
    result['sources'] = [{'id': 'public-id-' + str(i) * 100} for i in range(50)]
    assert assisted.preview(q, result)['code'] == 'prompt_bound'
    assert not assisted._previews and not assisted.LEDGER.exists()


def test_preview_cancel_confirm_and_repeat_are_local_and_idempotent(configured):
    q, result = request()
    preview = assisted.preview(q, result)
    assert preview['state'] == 'preview' and '家电' in preview['preview_text']
    assert q.question not in preview['preview_text']
    assert preview['payload_preview'] == assisted._previews[preview['ticket']]['payload']
    assert q.question not in str(preview['payload_preview'])
    assert '2025年家电补贴办理流程是什么？' not in str(assisted._previews[preview['ticket']]['payload'])
    assert assisted.cancel(preview['ticket'])
    assert assisted.confirm(preview['ticket'], preview['digest'])['code'] == 'preview_expired'
    assert not assisted.LEDGER.exists()
    preview = assisted.preview(q, result)
    answer = assisted.confirm(preview['ticket'], preview['digest'])
    assert answer['state'] == 'mock_verified' and answer['guarded_tool_mode'] == result['intent']
    assert assisted.confirm(preview['ticket'], preview['digest'])['code'] == 'preview_expired'
    with sqlite3.connect(assisted.LEDGER) as db:
        rows = db.execute('SELECT state,reserve,actual FROM attempts').fetchall()
    assert rows == [('mock_verified', assisted.RESERVE_MICROYUAN, 344)]


def test_wrong_digest_does_not_send_or_charge(configured):
    q, result = request()
    p = assisted.preview(q, result)
    assert assisted.confirm(p['ticket'], '0'*64)['code'] == 'preview_expired'
    assert not assisted.LEDGER.exists()


def test_concurrent_budget_reservation_admits_once(configured, monkeypatch):
    monkeypatch.setenv('POLICY_ASSISTED_BUDGET_MICROYUAN', str(assisted.RESERVE_MICROYUAN))
    q, result = request()
    previews = [assisted.preview(q, result) for _ in range(4)]
    entered, release = Event(), Event()
    calls = []
    def transport(payload, key):
        calls.append(payload)
        entered.set()
        assert release.wait(10)
        return assisted._mock(payload, result)
    with ThreadPoolExecutor(max_workers=4) as pool:
        first = pool.submit(assisted.confirm, previews[0]['ticket'], previews[0]['digest'], transport=transport)
        try:
            assert entered.wait(10)
            others = list(pool.map(lambda p: assisted.confirm(p['ticket'], p['digest'], transport=transport), previews[1:]))
            assert others == [{'state': 'fallback', 'code': 'pending_settlement'}] * 3
        finally:
            release.set()
        assert first.result(timeout=10)['state'] == 'mock_verified'
    assert len(calls) == 1
    with sqlite3.connect(assisted.LEDGER) as db:
        assert db.execute('SELECT state,reserve,actual FROM attempts').fetchall() == [('mock_verified', assisted.RESERVE_MICROYUAN, 344)]
    exhausted = assisted.preview(q, result)
    assert assisted.confirm(exhausted['ticket'], exhausted['digest'], transport=transport)['code'] == 'budget'
    assert len(calls) == 1


def test_unknown_usage_stops_future_attempts(configured):
    q, result = request()
    p = assisted.preview(q, result)
    bad = lambda payload, key: ({'model': assisted.MODEL, 'choices': [{'message': {'content': '{}'}}]}, 200)
    assert assisted.confirm(p['ticket'], p['digest'], transport=bad)['code'] == 'unknown_or_invalid_usage'
    second = assisted.preview(q, result)
    assert assisted.confirm(second['ticket'], second['digest'])['code'] == 'stopped'
    with sqlite3.connect(assisted.LEDGER) as db:
        assert db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == 1


def test_invalid_model_plan_stops_without_changing_local_facts(configured):
    q, result = request()
    original_sources = result['sources']
    p = assisted.preview(q, result)
    bad = lambda payload, key: ({'model': assisted.MODEL,
        'usage': {'prompt_tokens': 60, 'completion_tokens': 28},
        'choices': [{'message': {'content': '{"user_goal":"procedure","guarded_tool_mode":"estimate","focus":"none","action":"verify_official"}'}}]}, 200)
    assert assisted.confirm(p['ticket'], p['digest'], transport=bad)['code'] == 'unknown_or_invalid_usage'
    assert result['sources'] == original_sources and result.get('online_guidance') is None
    p = assisted.preview(q, result)
    assert assisted.confirm(p['ticket'], p['digest'])['code'] == 'stopped'


def test_provider_failure_stops_and_reserves_full_amount(configured):
    q, result = request()
    p = assisted.preview(q, result)
    def failed(payload, key):
        raise TimeoutError('synthetic local timeout')
    assert assisted.confirm(p['ticket'], p['digest'], transport=failed)['code'] == 'unknown_or_invalid_usage'
    with sqlite3.connect(assisted.LEDGER) as db:
        assert db.execute('SELECT state,reserve,actual FROM attempts').fetchall() == [
            ('unknown_or_invalid_usage', assisted.RESERVE_MICROYUAN, None)]
        assert db.execute('SELECT COUNT(*) FROM stop').fetchone()[0] == 1


def test_crashed_request_blocks_next_confirmation_after_restart(configured):
    child = r'''
import os, sys
from pathlib import Path
import policy_online_assisted as assisted
from product_answer_api import ProductAnswerRequest, build_product_answer
assisted.LEDGER = Path(sys.argv[1])
os.environ['POLICY_ASSISTED_ENABLED'] = '1'
os.environ['POLICY_ASSISTED_TRANSPORT'] = 'mock'
os.environ['POLICY_ASSISTED_BUDGET_MICROYUAN'] = '102400'
request = ProductAnswerRequest(question='2025年家电补贴办理流程是什么？')
preview = assisted.preview(request, build_product_answer(request))
def crash(payload, key):
    os._exit(17)
assisted.confirm(preview['ticket'], preview['digest'], transport=crash)
'''
    run = subprocess.run([sys.executable, '-c', child, str(assisted.LEDGER)],
                         cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=15)
    assert run.returncode == 17
    with sqlite3.connect(assisted.LEDGER) as db:
        before = db.execute('SELECT * FROM attempts').fetchall()
    assert len(before) == 1 and before[0][2:5] == ('reserved', assisted.RESERVE_MICROYUAN, None)
    q, result = request()
    next_preview = assisted.preview(q, result)
    def never_send(*args):
        pytest.fail('transport must not be entered with an unsettled reservation')
    assert assisted.confirm(next_preview['ticket'], next_preview['digest'], transport=never_send) == {
        'state': 'fallback', 'code': 'pending_settlement'}
    with sqlite3.connect(assisted.LEDGER) as db:
        assert db.execute('SELECT * FROM attempts').fetchall() == before


def test_corrupt_ledger_falls_back_without_transport_and_preserves_local_answer(configured, monkeypatch):
    q, result = request()
    assisted.LEDGER.write_bytes(b'synthetic corrupt ledger')
    def never_send(*args):
        pytest.fail('transport must not be entered if ledger cannot be read')
    monkeypatch.setattr(assisted, '_mock', never_send)
    with configured as client:
        body = q.model_dump()
        before = client.post('/api/answer', json=body).json()
        ticket = client.post('/api/assist/preview', json=body).json()
        response = client.post('/api/assist/confirm', json={'ticket': ticket['ticket'], 'digest': ticket['digest']})
        assert response.status_code == 200 and response.json() == {'state': 'fallback', 'code': 'ledger_unavailable'}
        after = client.post('/api/answer', json=body).json()
        assert after['sources'] == before['sources'] and after['status'] == before['status']
    assert assisted.LEDGER.read_bytes() == b'synthetic corrupt ledger'


def test_settlement_unavailable_preserves_reservation_and_blocks_next_transport(configured, monkeypatch):
    q, result = request()
    p = assisted.preview(q, result)
    calls = []
    def transport(payload, key):
        calls.append(payload)
        return assisted._mock(payload, result)
    def fail_finish(*args, **kwargs):
        raise sqlite3.OperationalError('synthetic settlement failure')
    with monkeypatch.context() as m:
        m.setattr(assisted, '_finish', fail_finish)
        assert assisted.confirm(p['ticket'], p['digest'], transport=transport)['code'] == 'pending_settlement'
    next_preview = assisted.preview(q, result)
    assert assisted.confirm(next_preview['ticket'], next_preview['digest'], transport=transport)['code'] == 'pending_settlement'
    assert len(calls) == 1
    with sqlite3.connect(assisted.LEDGER) as db:
        assert db.execute('SELECT state,reserve,actual FROM attempts').fetchall() == [('reserved', assisted.RESERVE_MICROYUAN, None)]


def test_actual_api_is_preview_then_explicit_confirm(configured):
    with configured as client:
        q = {'question': '2025年家电补贴办理流程是什么？'}
        local = client.post('/api/answer', json=q).json()
        assert local['online_guidance'] is None
        p = client.post('/api/assist/preview', json=q).json()
        assert p['state'] == 'preview'
        assert client.post('/api/assist/cancel', json={'ticket': p['ticket']}).json()['state'] == 'cancelled'
        assert client.post('/api/assist/confirm', json={'ticket': p['ticket'], 'digest': p['digest']}).json()['code'] == 'preview_expired'
        p = client.post('/api/assist/preview', json=q).json()
        assert client.post('/api/assist/confirm', json={'ticket': p['ticket'], 'digest': p['digest']}).json()['state'] == 'mock_verified'
