"""
大模型调用模块 - 支持千帆和OpenAI兼容接口
"""

import threading

import config

if config.USE_QIANFAN:
    import qianfan
else:
    from openai import OpenAI


class LLMClient:
    """大模型客户端"""

    def __init__(self):
        if config.USE_QIANFAN:
            print("使用百度千帆模型")
            self.client = qianfan.ChatCompletion()
        else:
            print(f"使用OpenAI兼容接口: {config.OPENAI_BASE_URL}")
            self.client = OpenAI(
                api_key=config.OPENAI_API_KEY,
                base_url=config.OPENAI_BASE_URL,
                timeout=120.0,  # 增加到120秒超时，适应复杂推荐任务
                max_retries=3,  # 增加重试次数提高成功率
            )

    def chat(self, messages: list, stream: bool = False) -> str:
        """调用大模型进行对话"""
        try:
            if config.USE_QIANFAN:
                return self._chat_qianfan(messages, stream)
            else:
                return self._chat_openai(messages, stream)
        except Exception as e:
            error_msg = str(e)
            print(f"调用大模型失败: {error_msg}")

            # 降级方案：基于检索结果生成简单回答
            if "Connection error" in error_msg or "timeout" in error_msg.lower():
                return self._fallback_answer(messages)

            return f"抱歉，系统出现错误: {error_msg}"

    def _fallback_answer(self, messages: list) -> str:
        """LLM 不可用时的兜底回复（不内嵌政策数值，避免过期数据误导用户）"""
        return (
            "抱歉，AI 服务暂时不可用，无法为您提供实时政策解读。\n\n"
            "您可以通过以下方式获取准确信息：\n"
            "1. 拨打政务服务热线 **12345**\n"
            "2. 访问济南市政府官网 www.jinan.gov.cn\n"
            "3. 前往当地商务部门或家电卖场咨询\n\n"
            "服务恢复后，您可以直接在本系统提问获取精准计算结果。"
        )

    def _chat_qianfan(self, messages: list, stream: bool = False) -> str:
        """千帆接口调用"""
        resp = self.client.do(
            model=config.QIANFAN_MODEL, messages=messages, stream=stream
        )

        if stream:
            full_response = ""
            for chunk in resp:
                if chunk.get("result"):
                    full_response += chunk["result"]
            return full_response
        else:
            return resp["result"]

    def _chat_openai(self, messages: list, stream: bool = False) -> str:
        """OpenAI兼容接口调用(优化版:支持温度和token限制)"""
        response = self.client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=messages,
            stream=stream,
            temperature=0.7,  # 控制创造性,0.7适合问答
            max_tokens=2000,  # 限制输出长度,避免超长响应
            top_p=0.9,  # 核采样参数
        )

        if stream:
            full_response = ""
            for chunk in response:
                if chunk.choices[0].delta.content:
                    full_response += chunk.choices[0].delta.content
            return full_response
        else:
            return response.choices[0].message.content

    def chat_stream(
        self, messages: list, temperature: float = 0.7, max_tokens: int = 2000
    ):
        """
        流式对话：返回 generator，逐 token yield 文本片段。
        用法：
            for chunk in llm.chat_stream(messages):
                print(chunk, end="")
        已知限制：流式路径不统计 token 用量（stream=True 默认不返回 usage），
        成本展示仅非流式路径生效。
        """
        response = self.client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=messages,
            stream=True,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        for chunk in response:
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content

    def generate_answer(self, question: str, context: str) -> str:
        """基于检索上下文生成答案"""
        messages = [
            {"role": "user", "content": config.SYSTEM_PROMPT},
            {"role": "assistant", "content": "好的,我会严格基于政策文件内容进行回答。"},
            {
                "role": "user",
                "content": f"""以下是相关的政策文件内容:

{context}

请基于以上内容回答用户问题: {question}

如果上述内容无法回答该问题,请明确告知用户。""",
            },
        ]

        return self.chat(messages)


# ── 模块级单例（进程内只创建一次 OpenAI 客户端，双检锁保证线程安全）──
_llm_instance = None
_llm_lock = threading.Lock()


def get_llm_client():
    global _llm_instance
    if _llm_instance is None:
        with _llm_lock:
            if _llm_instance is None:
                _llm_instance = LLMClient()
    return _llm_instance


if __name__ == "__main__":
    # 测试大模型调用
    client = LLMClient()

    test_context = """
    济南市2025年家电以旧换新补贴实施细则:
    1. 补贴标准: 2级能效15%、1级能效20%，单件最高不超过2000元
    2. 适用范围: 电视机、冰箱、洗衣机、空调等
    3. 申请时间: 2025年1月1日至12月31日
    """

    test_question = "家电以旧换新补贴最高多少钱?"

    print("测试问题:", test_question)
    print("\n生成回答:")
    answer = client.generate_answer(test_question, test_context)
    print(answer)
