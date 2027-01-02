import pytest
from fastapi.testclient import TestClient
import app,policy_online_guidance,policy_online_assisted

OLD25=['家电补贴范围','家电补贴标准','家电补贴办理流程','数码补贴范围','数码补贴标准','数码补贴办理流程','家电补贴资格如何核销','数码补贴资格如何核销','家电交旧回收要求','家电销售发票要求','数码销售发票要求','数码拆封激活要求']
OLD26=['家电数码补贴范围','家电补贴办理流程','家电活动什么时候截止','家电发票要求','家电送货安装期限']
PAUSE='2025年12月4日家电补贴还有哪些资格可领？'
NATIONAL='2027年国家消费品以旧换新政策支持范围是什么？'
QUERIES=[f'2025年{x}' for x in OLD25]+[f'2026年{x}' for x in OLD26]+[PAUSE,NATIONAL]


def test_library_all_19_actual_queries_never_enter_any_model_or_credential(monkeypatch):
    monkeypatch.setattr(app,'AGENT_MODE','online_evaluation')
    def forbidden(*args,**kw): pytest.fail('policy library must never invoke online guide/provider')
    monkeypatch.setattr(policy_online_guidance,'guide',forbidden)
    monkeypatch.setattr(policy_online_guidance,'provider',forbidden)
    monkeypatch.setattr(policy_online_assisted,'provider',forbidden)
    monkeypatch.setattr(policy_online_assisted,'preview',forbidden)
    # No access to either env credential in the read-only library path.
    environment=policy_online_guidance.os.environ; orig=environment.get
    def guarded_get(key,default=None):
        if key in ('DASHSCOPE_API_KEY','POLICY_ASSISTED_API_KEY'):pytest.fail('library must never read key')
        return orig(key,default)
    monkeypatch.setattr(environment,'get',guarded_get)
    with TestClient(app.app) as c:
        results={}
        for q in QUERIES:
            r=c.post('/api/policy-library/query',json={'question':q});assert r.status_code==200
            d=r.json();assert d['local_only'] is True and set(d)=={'sources','local_only'}
            results[q]=[s['id'] for s in d['sources']]
        assert results[PAUSE]==['P25-PAUSE']
        assert results[NATIONAL]==['N27-NOTICE','N27-ATTACHMENT']
        assert len({s for v in results.values() for s in v})==21
        assert c.post('/api/policy-library/query',json={'question':'2027年济南现在能领冰箱补贴吗？'}).json()['local_only'] is True
        assert c.post('/api/policy-library/query',json={'question':PAUSE,'mode':'estimate','facts':{'purchase_amount':1}}).status_code==422


def test_actual_official_source_metadata_preserves_boundary_and_url(monkeypatch):
    monkeypatch.setattr(app,'AGENT_MODE','online_assisted')
    with TestClient(app.app) as c:
        pause=c.post('/api/policy-library/query',json={'question':PAUSE}).json()['sources'][0]
        assert pause['policy_year']==2025 and pause['published']=='2025-12-01' and pause['validity']=='historical_archive_only'
        assert pause['source_url']=='https://jnbusiness.jinan.gov.cn/col8672/art/2025/art_8672_4785334.html' and pause['retrieved_at']
        national=c.post('/api/policy-library/query',json={'question':NATIONAL}).json()['sources']
        assert len(national)==2 and all(s['policy_year']==2027 and s['published']=='2026-12-29' and s['validity']=='national_context_local_unverified' and s['retrieved_at'] for s in national)
        assert national[0]['source_format']=='official_html_summary' and national[1]['source_format']=='official_pdf_summary'
        assert national[0]['source_url'].startswith('https://www.ndrc.gov.cn/') and national[1]['source_url'].endswith('.pdf')
