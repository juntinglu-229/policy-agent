"""
test_review_fixes.py — review 修复项回归测试

覆盖：
  1. needs_compression 阈值边界
  2. compress_history 走裸 client，异常/空内容时保留原文
  3. PolicyAgent._set_summary / _background_compress 单飞（不重复起线程）+ 复位
  4. _background_compress 快照不匹配时不覆盖新摘要
  5. _safe_docs_path 路径穿越/目录/空串校验
  6. memory_node 记录用户原话（original_question）而非改写句
  7. _llm_relevance_check 对 llm.chat() 失败话术保守放行

全部 mock，不调真实 LLM、不加载模型。
"""

import os
import sys
import threading
import time
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

import config
import agent as agent_mod
import app as app_mod
from nodes.memory_node import memory_node, compress_history, needs_compression
from nodes.intent_node import _llm_relevance_check


# ── 1. needs_compression ──────────────────────────────────────


class TestNeedsCompression:
    def test_499_false(self):
        assert needs_compression("字" * 499) is False

    def test_500_true(self):
        assert needs_compression("字" * 500) is True

    def test_empty_false(self):
        assert needs_compression("") is False

    def test_none_false(self):
        assert needs_compression(None) is False


# ── 2. compress_history ───────────────────────────────────────


def _fake_llm(create_fn):
    """构造假 LLMClient：llm.client.chat.completions.create = create_fn"""
    fake = mock.MagicMock()
    fake.client.chat.completions.create.side_effect = create_fn
    return fake


def _fake_resp(content):
    resp = mock.MagicMock()
    resp.choices = [mock.MagicMock()]
    resp.choices[0].message.content = content
    return resp


class TestCompressHistory:
    def test_exception_returns_original(self):
        def boom(**kwargs):
            raise RuntimeError("network down")

        with mock.patch("llm_client.get_llm_client", return_value=_fake_llm(boom)):
            out = compress_history("原始历史内容")
        assert out == "原始历史内容"

    def test_normal_returns_compressed(self):
        fake = _fake_llm(lambda **kwargs: _fake_resp("  压缩后的摘要  "))
        with mock.patch("llm_client.get_llm_client", return_value=fake):
            out = compress_history("原始历史内容")
        assert out == "压缩后的摘要"

    def test_empty_content_returns_original(self):
        fake = _fake_llm(lambda **kwargs: _fake_resp("   "))
        with mock.patch("llm_client.get_llm_client", return_value=fake):
            out = compress_history("原始历史内容")
        assert out == "原始历史内容"


# ── 3 & 4. PolicyAgent 摘要写回 / 后台压缩 ───────────────────


def _new_agent():
    """绕过 __init__，手工装配摘要相关字段"""
    a = object.__new__(agent_mod.PolicyAgent)
    a._conversation_summary = ""
    a._summary_lock = threading.Lock()
    a._compressing = False
    return a


def _wait_until(predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class TestBackgroundCompress:
    def test_single_flight_and_reset(self):
        a = _new_agent()
        started = []
        real_thread = threading.Thread

        def fake_thread(*args, **kwargs):
            t = real_thread(*args, **kwargs)
            started.append(t)
            return t

        def slow_compress(history):
            time.sleep(0.3)
            return "C"

        with (
            mock.patch.object(agent_mod, "compress_history", side_effect=slow_compress),
            mock.patch.object(agent_mod.threading, "Thread", side_effect=fake_thread),
        ):
            a._set_summary("字" * 600)
            a._set_summary("字" * 600)
            assert len(started) == 1, "压缩在途时不应再起第二个线程"
            assert a._compressing is True
            started[0].join(timeout=3)

        assert not started[0].is_alive()
        assert a._compressing is False
        assert a._conversation_summary == "C"

    def test_snapshot_mismatch_does_not_overwrite(self):
        a = _new_agent()
        a._conversation_summary = "新摘要"
        with mock.patch.object(agent_mod, "compress_history", return_value="压缩后"):
            a._background_compress("旧快照")
        assert a._conversation_summary == "新摘要"
        assert a._compressing is False


# ── 5. _safe_docs_path ────────────────────────────────────────


class TestSafeDocsPath:
    def _patch_docs_dir(self, tmp_path):
        docs = tmp_path / "docs"
        docs.mkdir(exist_ok=True)
        return docs, mock.patch.object(config, "DOCS_DIR", str(docs))

    def test_absolute_outside_400(self, tmp_path):
        docs, p = self._patch_docs_dir(tmp_path)
        with p:
            with pytest.raises(app_mod.HTTPException) as exc:
                app_mod._safe_docs_path(str(tmp_path.parent / "outside.txt"))
        assert exc.value.status_code == 400

    def test_parent_traversal_400(self, tmp_path):
        docs, p = self._patch_docs_dir(tmp_path)
        with p:
            with pytest.raises(app_mod.HTTPException) as exc:
                app_mod._safe_docs_path("../x")
        assert exc.value.status_code == 400

    def test_sibling_same_prefix_400(self, tmp_path):
        docs, p = self._patch_docs_dir(tmp_path)
        sibling = tmp_path / "docs2"
        sibling.mkdir(exist_ok=True)
        (sibling / "f.txt").write_text("hi", encoding="utf-8")
        with p:
            with pytest.raises(app_mod.HTTPException) as exc:
                app_mod._safe_docs_path("../docs2/f.txt")
        assert exc.value.status_code == 400

    def test_empty_400(self, tmp_path):
        docs, p = self._patch_docs_dir(tmp_path)
        with p:
            with pytest.raises(app_mod.HTTPException) as exc:
                app_mod._safe_docs_path("")
        assert exc.value.status_code == 400

    def test_dir_400(self, tmp_path):
        docs, p = self._patch_docs_dir(tmp_path)
        with p:
            with pytest.raises(app_mod.HTTPException) as exc:
                app_mod._safe_docs_path(".")
        assert exc.value.status_code == 400

    def test_valid_relative_file_ok(self, tmp_path):
        docs, p = self._patch_docs_dir(tmp_path)
        f = docs / "valid.txt"
        f.write_text("内容", encoding="utf-8")
        with p:
            out = app_mod._safe_docs_path("valid.txt")
        assert out == str(f.resolve())


# ── 6. memory_node 用原话 ─────────────────────────────────────


class TestMemoryNodeOriginalQuestion:
    def test_uses_original_question(self):
        state = {
            "question": "改写句",
            "original_question": "原话",
            "answer": "答案内容",
            "conversation_summary": "",
            "node_path": [],
        }
        out = memory_node(state)
        summary = out["conversation_summary"]
        assert "原话" in summary
        assert "改写句" not in summary


# ── 7. _llm_relevance_check 防误拒 ────────────────────────────


class TestLlmRelevanceCheck:
    def _fake_llm_returning(self, text):
        fake = mock.MagicMock()
        fake.chat.return_value = text
        return fake

    def test_llm_error_message_passes(self):
        fake = self._fake_llm_returning("抱歉，系统出现错误: timeout")
        with mock.patch("llm_client.get_llm_client", return_value=fake):
            assert _llm_relevance_check("随便问一句") is True

    def test_no_returns_false(self):
        fake = self._fake_llm_returning("否")
        with mock.patch("llm_client.get_llm_client", return_value=fake):
            assert _llm_relevance_check("今天天气怎么样") is False

    def test_yes_returns_true(self):
        fake = self._fake_llm_returning("是")
        with mock.patch("llm_client.get_llm_client", return_value=fake):
            assert _llm_relevance_check("家电补贴怎么领") is True
