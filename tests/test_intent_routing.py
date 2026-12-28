import unittest.mock
from unittest.mock import patch, MagicMock
import pytest
from nodes.intent_node import intent_node
from agent import PolicyAgent
import threading


def make_agent():
    """构造agent实例"""
    a = object.__new__(PolicyAgent)
    a._graph = object()  # 非 None，跳过 initialize()
    a.conversation_history = []
    a._conversation_summary = ""
    a._summary_lock = threading.Lock()
    a._compressing = False
    a.metrics = {
        "total_queries": 0,
        "successful_queries": 0,
        "rejected_queries": 0,
        "failed_queries": 0,
        "latency_history_ms": [],
        "avg_latency": 0.0,
    }
    return a


# A组：意图分类参数化测试
@pytest.mark.parametrize(
    "question,intent_type",
    [
        ("我有15000元预算，怎么搭配买冰箱和手机最优", "RECOMMENDATION"),
        ("3000元的冰箱能补多少钱", "CALCULATION"),
        ("以旧换新国补和地方补贴可以叠加享受吗", "COMPLEX"),
        ("哪些品牌参与以旧换新活动", "DATA_QUERY"),
        ("以旧换新补贴的申请流程是什么", "POLICY_QA"),
    ],
)
def test_intent_classification(question, intent_type):
    """测试意图分类"""
    result = intent_node({"question": question, "node_path": [], "timings": {}})
    assert result["intent_type"] == intent_type


# B组：拒绝路径测试
def test_sensitive_word_rejection():
    """测试敏感词拒绝"""
    with patch("nodes.intent_node.config.REJECTION_KEYWORDS", ["违法"]):
        result = intent_node(
            {"question": "怎么用违法手段骗补贴", "node_path": [], "timings": {}}
        )
        assert result["should_reject"] is True
        assert result["intent_type"] is None
        assert "敏感词" in result["rejection_reason"]


def test_outside_domain_rejection():
    """测试域外拒绝"""
    with patch("nodes.intent_node._llm_relevance_check", return_value=False):
        result = intent_node(
            {"question": "今天天气怎么样", "node_path": [], "timings": {}}
        )
        assert result["should_reject"] is True
        assert result["intent_type"] is None
        assert "政策无关" in result["rejection_reason"]


def test_llm_failure_conservative_allow():
    """测试LLM故障保守放行"""
    with (
        patch("nodes.intent_node._llm_relevance_check", return_value=True),
        patch("nodes.intent_node._llm_routing", return_value=("POLICY_QA", 0.6)),
    ):
        result = intent_node(
            {"question": "今天天气怎么样", "node_path": [], "timings": {}}
        )
        assert result["should_reject"] is False
        assert result["intent_type"] == "POLICY_QA"


# C组：query_stream流式路由回归测试
def test_normal_retrieval_stream():
    """测试正常检索流"""
    agent = make_agent()

    # Mock各个节点
    with (
        patch(
            "nodes.intent_node.intent_node",
            return_value={
                "intent_type": "POLICY_QA",
                "intent_confidence": 0.9,
                "should_reject": False,
                "rejection_reason": None,
                "node_path": ["intent"],
                "timings": {},
            },
        ),
        patch(
            "nodes.retrieve_node.retrieve_node",
            return_value={
                "retrieved_docs": [
                    {"content": "政策内容" * 10, "source": "测试文件", "score": 0.5}
                ],
                "retrieval_latency_ms": 1.0,
                "node_path": ["intent", "retrieve"],
                "timings": {},
                "error": None,
            },
        ),
        patch(
            "nodes.query_rewrite_node.query_rewrite_node",
            return_value={"node_path": ["intent", "rewrite"]},
        ),
        patch("llm_client.get_llm_client") as mock_client,
        patch("nodes.plan_execute_node.get_plan_execute_graph") as mock_plan_graph,
    ):
        # Mock LLM客户端
        mock_chat_stream = MagicMock()
        mock_chat_stream.return_value = ["补贴答案是", "每级能效20%比例"]
        mock_client_instance = MagicMock()
        mock_client_instance.chat_stream = mock_chat_stream
        mock_client.return_value = mock_client_instance

        # Mock fallback_node
        with patch(
            "agent.fallback_node",
            return_value={
                "answer": "FALLBACK_ANSWER_模板话术",
                "sources": [],
                "confidence": 0.0,
                "node_path": ["fallback"],
                "error": None,
            },
        ):
            events = list(agent.query_stream("测试问题"))
            event_types = [e["type"] for e in events]
            assert event_types == [
                "intent",
                "retrieval",
                "generating",
                "chunk",
                "chunk",
                "complete",
            ]

            # 检查complete事件的结果
            complete_event = next(e for e in events if e["type"] == "complete")
            assert complete_event["result"]["answer"] == "补贴答案是每级能效20%比例"


def test_low_confidence_fallback():
    """测试低置信度兜底"""
    agent = make_agent()

    with (
        patch(
            "nodes.intent_node.intent_node",
            return_value={
                "intent_type": "POLICY_QA",
                "intent_confidence": 0.2,
                "should_reject": False,
                "rejection_reason": None,
                "node_path": ["intent"],
                "timings": {},
            },
        ),
        patch("nodes.retrieve_node.retrieve_node") as mock_retrieve,
    ):
        # Mock fallback_node
        with patch(
            "agent.fallback_node",
            return_value={
                "answer": "FALLBACK_ANSWER_模板话术",
                "sources": [],
                "confidence": 0.0,
                "node_path": ["fallback"],
                "error": None,
            },
        ):
            events = list(agent.query_stream("测试问题"))
            event_types = [e["type"] for e in events]
            assert event_types == ["intent", "complete"]

            # 检查complete事件的结果
            complete_event = next(e for e in events if e["type"] == "complete")
            assert complete_event["result"]["answer"] == "FALLBACK_ANSWER_模板话术"

            # 确保retrieve没有被调用
            mock_retrieve.assert_not_called()


def test_empty_retrieval_fallback():
    """测试检索为空兜底"""
    agent = make_agent()

    with (
        patch(
            "nodes.intent_node.intent_node",
            return_value={
                "intent_type": "POLICY_QA",
                "intent_confidence": 0.9,
                "should_reject": False,
                "rejection_reason": None,
                "node_path": ["intent"],
                "timings": {},
            },
        ),
        patch(
            "nodes.retrieve_node.retrieve_node",
            return_value={
                "retrieved_docs": [],
                "retrieval_latency_ms": 1.0,
                "node_path": ["intent", "retrieve"],
                "timings": {},
                "error": None,
            },
        ),
        patch(
            "nodes.query_rewrite_node.query_rewrite_node",
            return_value={"node_path": ["intent", "rewrite"]},
        ),
    ):
        # Mock fallback_node
        with patch(
            "agent.fallback_node",
            return_value={
                "answer": "FALLBACK_ANSWER_模板话术",
                "sources": [],
                "confidence": 0.0,
                "node_path": ["fallback"],
                "error": None,
            },
        ):
            events = list(agent.query_stream("测试问题"))
            event_types = [e["type"] for e in events]
            assert event_types == ["intent", "retrieval", "complete"]

            # 检查complete事件的结果
            complete_event = next(e for e in events if e["type"] == "complete")
            assert complete_event["result"]["answer"] == "FALLBACK_ANSWER_模板话术"


def test_tool_failure_degradation():
    """测试工具失败降级"""
    agent = make_agent()

    with (
        patch(
            "nodes.intent_node.intent_node",
            return_value={
                "intent_type": "CALCULATION",
                "intent_confidence": 0.9,
                "should_reject": False,
                "rejection_reason": None,
                "node_path": ["intent"],
                "timings": {},
            },
        ),
        patch(
            "nodes.retrieve_node.retrieve_node",
            return_value={
                "retrieved_docs": [
                    {"content": "政策内容" * 10, "source": "测试文件", "score": 0.5}
                ],
                "retrieval_latency_ms": 1.0,
                "node_path": ["intent", "retrieve"],
                "timings": {},
                "error": None,
            },
        ),
        patch(
            "nodes.tool_node.tool_node",
            return_value={
                "tool_name": "calc",
                "tool_result": None,
                "tool_success": False,
                "node_path": ["intent", "tool"],
                "timings": {},
                "error": None,
            },
        ),
        patch(
            "nodes.query_rewrite_node.query_rewrite_node",
            return_value={"node_path": ["intent", "rewrite"]},
        ),
        patch("llm_client.get_llm_client") as mock_client,
    ):
        # Mock LLM客户端
        mock_chat_stream = MagicMock()
        mock_chat_stream.return_value = ["补贴答案是", "每级能效20%比例"]
        mock_client_instance = MagicMock()
        mock_client_instance.chat_stream = mock_chat_stream
        mock_client.return_value = mock_client_instance

        # Mock fallback_node
        with patch(
            "agent.fallback_node",
            return_value={
                "answer": "FALLBACK_ANSWER_模板话术",
                "sources": [],
                "confidence": 0.0,
                "node_path": ["fallback"],
                "error": None,
            },
        ):
            events = list(agent.query_stream("测试问题"))
            event_types = [e["type"] for e in events]
            # 工具失败应该包含tool和retrieval，然后是generating和complete
            assert "tool" in event_types
            assert "retrieval" in event_types
            assert "generating" in event_types
            assert "complete" in event_types


def test_complex_failure_fallback():
    """测试COMPLEX失败兜底"""
    agent = make_agent()

    with (
        patch(
            "nodes.intent_node.intent_node",
            return_value={
                "intent_type": "COMPLEX",
                "intent_confidence": 0.9,
                "should_reject": False,
                "rejection_reason": None,
                "node_path": ["intent"],
                "timings": {},
            },
        ),
        patch(
            "nodes.retrieve_node.retrieve_node",
            return_value={
                "retrieved_docs": [
                    {"content": "政策内容" * 10, "source": "测试文件", "score": 0.5}
                ],
                "retrieval_latency_ms": 1.0,
                "node_path": ["intent", "retrieve"],
                "timings": {},
                "error": None,
            },
        ),
        patch(
            "nodes.query_rewrite_node.query_rewrite_node",
            return_value={"node_path": ["intent", "rewrite"]},
        ),
        patch("nodes.plan_execute_node.get_plan_execute_graph") as mock_plan_graph,
    ):
        # Mock计划执行图
        mock_invoke_result = MagicMock()
        mock_invoke_result.return_value = {
            "answer": "",
            "error": "synthesize_node error: boom",
            "node_path": ["intent", "plan"],
            "timings": {},
        }
        mock_plan_graph.return_value.invoke = mock_invoke_result

        # Mock fallback_node
        with patch(
            "agent.fallback_node",
            return_value={
                "answer": "FALLBACK_ANSWER_模板话术",
                "sources": [],
                "confidence": 0.0,
                "node_path": ["fallback"],
                "error": None,
            },
        ):
            events = list(agent.query_stream("测试问题"))
            event_types = [e["type"] for e in events]
            # 应该包含planning、chunk和complete
            assert "planning" in event_types
            assert "complete" in event_types

            # 检查是否包含chunk（因为fallback答案非空）
            chunk_events = [e for e in events if e["type"] == "chunk"]
            assert len(chunk_events) > 0

            # 检查complete事件的结果
            complete_event = next(e for e in events if e["type"] == "complete")
            assert complete_event["result"]["answer"] == "FALLBACK_ANSWER_模板话术"
