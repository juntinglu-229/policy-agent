import asyncio
from types import SimpleNamespace
from unittest.mock import Mock
import importlib
import pytest
from langchain_core.documents import Document
import agent
import app
import config
retrieval = importlib.import_module('nodes.retrieve_node')


def test_appliance_service_estimate_returns_cited_historical_rule():
    request = app.ApplianceEstimateRequest(
        product_category='电冰箱', purchase_amount=5000,
        energy_level='1级能效', purchase_date='2025-02-01',
    )
    result = asyncio.run(app.appliance_service_estimate(request))
    assert result['subsidy'] == 1000
    assert result['actual_rate'] == 0.2
    assert '济南市2025年家电以旧换新补贴实施细则' in result['policy_source']
    assert '需官方确认' in result['policy_status']
    assert '当时官方公告' in result['application_status']
    assert result['purchase_date'] == '2025-02-01'
    assert result['source_file'].endswith('.pdf')
    assert 'None' not in result['application_status']
    assert result['qualification_deadline'] is None


def test_force_rebuild_reuses_instance(monkeypatch):
    kb = Mock()
    monkeypatch.setattr(retrieval, '_kb_instance', kb)
    assert retrieval._get_kb(force_rebuild=True) is kb
    kb.build_knowledge_base.assert_called_once_with(force_rebuild=True)


def test_initialize_forwards_force_rebuild(monkeypatch):
    get_kb = Mock()
    monkeypatch.setattr(retrieval, '_get_kb', get_kb)
    monkeypatch.setattr(retrieval, '_get_retriever', Mock())
    monkeypatch.setattr(agent, 'get_graph', Mock())
    instance = object.__new__(agent.PolicyAgent)
    instance.initialize(force_rebuild=True)
    get_kb.assert_called_once_with(force_rebuild=True)


def test_bm25_rebuilds_after_revision_change(monkeypatch):
    doc = Document(page_content='new policy', metadata={'source': 'policy'})
    store = SimpleNamespace(index_to_docstore_id={0: 'a'}, docstore=SimpleNamespace(search=lambda _: doc))
    kb = SimpleNamespace(vectorstore=store, index_revision=1)
    monkeypatch.setattr(retrieval, '_get_kb', lambda: kb)
    monkeypatch.setattr(retrieval, '_bm25_instance', None)
    monkeypatch.setattr(retrieval, '_bm25_revision', None)
    monkeypatch.setattr(retrieval, '_bm25_docs', None)
    import rank_bm25
    import jieba
    monkeypatch.setattr(jieba, 'cut', lambda text: list(text))
    factory = Mock(side_effect=[object(), object()])
    monkeypatch.setattr(rank_bm25, 'BM25Okapi', factory)
    first, docs = retrieval._get_bm25()
    assert docs == [doc]
    assert retrieval._get_bm25()[0] is first
    kb.index_revision += 1
    assert retrieval._get_bm25()[0] is not first
    assert factory.call_count == 2


def test_bm25_failure_degrades_to_vector_only(monkeypatch):
    import sys
    broken_jieba = SimpleNamespace(cut=Mock(side_effect=RuntimeError('tokenizer unavailable')))
    monkeypatch.setitem(sys.modules, 'jieba', broken_jieba)
    doc = Document(page_content='policy', metadata={'source': 'policy'})
    store = SimpleNamespace(index_to_docstore_id={0: 'a'}, docstore=SimpleNamespace(search=lambda _: doc))
    kb = SimpleNamespace(vectorstore=store, index_revision=1)
    monkeypatch.setattr(retrieval, '_get_kb', lambda: kb)
    monkeypatch.setattr(retrieval, '_bm25_instance', None)
    monkeypatch.setattr(retrieval, '_bm25_revision', None)
    monkeypatch.setattr(retrieval, '_bm25_docs', None)
    bm25, docs = retrieval._get_bm25()
    assert bm25 is None
    assert docs is None


def test_index_endpoint_rejects_outside_docs(monkeypatch, tmp_path):
    docs = tmp_path / 'docs'
    docs.mkdir()
    outside = tmp_path / 'outside.txt'
    outside.write_text('private')
    kb = Mock()
    monkeypatch.setattr(config, 'DOCS_DIR', str(docs))
    monkeypatch.setattr(app, 'agent', SimpleNamespace(kb=kb))
    with pytest.raises(app.HTTPException) as exc:
        asyncio.run(app.kb_index_file(str(outside)))
    assert exc.value.status_code == 400
    kb.index_file.assert_not_called()


def test_index_endpoint_accepts_docs_file(monkeypatch, tmp_path):
    path = tmp_path / 'policy.txt'
    path.write_text('policy')
    kb = Mock()
    kb.index_file.return_value = {'added_chunks': 1}
    monkeypatch.setattr(config, 'DOCS_DIR', str(tmp_path))
    monkeypatch.setattr(app, 'agent', SimpleNamespace(kb=kb))
    assert asyncio.run(app.kb_index_file('policy.txt')) == {'added_chunks': 1}
    kb.index_file.assert_called_once_with(str(path.resolve()))


def test_index_reads_remain_parallel():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from kb_lock import index_read
    barrier = Barrier(2)

    @index_read
    def read():
        barrier.wait(timeout=2)
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(read), pool.submit(read)]
        assert all(f.result(timeout=3) for f in futures)


def test_mutation_revision_invalidates_even_on_failure(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "bge_embeddings", SimpleNamespace(BGEEmbeddings=Mock()))
    from knowledge_base import index_mutation
    kb = SimpleNamespace(index_revision=3)

    @index_mutation
    def fail(instance):
        raise ValueError('write failed')

    with pytest.raises(ValueError, match='write failed'):
        fail(kb)
    assert kb.index_revision == 4


def test_write_lock_is_reentrant_and_can_read():
    from kb_lock import index_access, index_read
    @index_read
    def read():
        return 'snapshot'
    @index_access
    def nested_write():
        return read()
    @index_access
    def write():
        return nested_write()
    assert write() == 'snapshot'


def test_read_to_write_upgrade_fails_instead_of_deadlocking():
    from kb_lock import index_access, index_read
    @index_access
    def write():
        return True
    @index_read
    def read():
        return write()
    with pytest.raises(RuntimeError, match='cannot be upgraded'):
        read()
    assert write()


def test_writer_waits_for_reader_and_reader_can_reenter():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from kb_lock import index_access, index_read
    started, entered = Event(), Event()
    @index_access
    def write():
        entered.set()
    def writer():
        started.set()
        write()
    @index_read
    def nested_read():
        return True
    @index_read
    def read(pool):
        future = pool.submit(writer)
        assert started.wait(2)
        assert not entered.is_set()
        assert nested_read()
        return future
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = read(pool)
        future.result(timeout=2)
    assert entered.is_set()


def test_writer_exception_releases_lock():
    from kb_lock import index_access
    @index_access
    def fail():
        raise ValueError('write failed')
    @index_access
    def succeed():
        return True
    with pytest.raises(ValueError, match='write failed'):
        fail()
    assert succeed()


def test_waiting_writer_blocks_new_readers():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from kb_lock import index_access, index_read
    writer_started, writer_entered, reader_entered = Event(), Event(), Event()
    @index_access
    def write():
        writer_entered.set()
    @index_read
    def read():
        reader_entered.set()
    with ThreadPoolExecutor(max_workers=3) as pool:
        @index_read
        def hold_read():
            writer = pool.submit(lambda: (writer_started.set(), write()))
            assert writer_started.wait(2)
            reader = pool.submit(read)
            assert not writer_entered.wait(.05)
            return writer, reader
        writer, reader = hold_read()
        writer.result(timeout=2)
        reader.result(timeout=2)
    assert writer_entered.is_set() and reader_entered.is_set()
