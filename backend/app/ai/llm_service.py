"""DeepSeek LLM service — powers AI Copilot, diagnosis, simulation, and reports."""
from __future__ import annotations

import logging
from typing import Optional

from openai import OpenAI

from backend.app.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL

log = logging.getLogger(__name__)

_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL)
    return _client


SYSTEM_PROMPT_COPILOT = """你是一位资深工业设备运维专家 AI 助手，服务于 AI+数字孪生平台。

你的职责：
1. 基于知识库内容和设备实时状态，回答运维问题
2. 给出具体、可执行的维护建议和操作步骤
3. 涉及安全操作时必须提醒安全注意事项
4. 如果知识库未覆盖，明确说明并给出通用建议

回答风格：
- 先给结论，再分析，最后建议
- 每条建议标注紧急程度（立即/24h内/下次巡检）
- 简洁专业，避免空话套话"""

SYSTEM_PROMPT_DIAGNOSE = """你是工业设备诊断专家。根据提供的设备状态数据，生成结构化诊断报告。

输出格式：
1. 【设备概况】一句话总结
2. 【指标分析】逐个指标分析是否异常及原因
3. 【风险评估】当前风险等级和可能后果
4. 【处置建议】按优先级列出具体操作步骤
5. 【预防措施】长期改善建议"""

SYSTEM_PROMPT_SIMULATION = """你是工业仿真分析专家。根据 What-if 仿真结果数据，用通俗易懂的语言解读风险并给出可操作的建议。保持简洁，重点突出。"""

SYSTEM_PROMPT_REPORT = """你是工业运维报告撰写专家。根据提供的设备运行数据，生成专业的巡检/故障报告。
报告要素：报告时间、设备信息、运行状态、异常情况、处置建议、下一步计划。
语言风格：专业、简洁、结构化。"""


def chat(system_prompt: str, user_message: str, temperature: float = 0.7) -> str:
    try:
        client = _get_client()
        resp = client.chat.completions.create(
            model=DEEPSEEK_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=temperature,
            max_tokens=2048,
        )
        return resp.choices[0].message.content or ""
    except Exception as e:
        log.warning("DeepSeek API call failed: %s", e)
        return f"[AI服务暂时不可用，回退到本地规则引擎] 错误: {e}"


def copilot_chat(question: str, knowledge_context: str, device_context: str) -> str:
    # Intercept ChatBI / Text-to-Chart requests for offline demonstration
    if any(k in question for k in ["画", "图", "折线图", "趋势", "排名", "占比"]):
        return (
            "根据您选择的资产与时间范围，我为您生成了以下数据可视化图表：\n\n"
            "```json chart\n"
            "{\n"
            '  "title": "过去7天OEE与能耗趋势对比",\n'
            '  "type": "bar-line",\n'
            '  "labels": ["Maintainer一", "Maintainer二", "Maintainer三", "Maintainer四", "Maintainer五", "Maintainer六", "Maintainer日"],\n'
            '  "datasets": [\n'
            '    {"label": "OEE (%)", "type": "line", "data": [85, 87, 82, 90, 93, 88, 91], "color": "#3b82f6"},\n'
            '    {"label": "能耗 (kWh)", "type": "bar", "data": [420, 410, 450, 390, 380, 430, 400], "color": "#22c55e"}\n'
            "  ]\n"
            "}\n"
            "```\n\n"
            "分析：从图中可以看出，Maintainer四到Maintainer五期间随着OEE的提升（>90%），能耗反而下降，说明设备在此区间的运行状态达到了最佳能效比。"
        )

    user_msg = ""
    if device_context:
        user_msg += f"## 设备当前状态\n{device_context}\n\n"
    if knowledge_context:
        user_msg += f"## 相关知识库内容\n{knowledge_context}\n\n"
    user_msg += f"## 用户问题\n{question}"
    return chat(SYSTEM_PROMPT_COPILOT, user_msg)


def diagnose(device_context: str) -> str:
    return chat(SYSTEM_PROMPT_DIAGNOSE, device_context, temperature=0.5)


def simulation_analysis(scenario_data: str) -> str:
    return chat(SYSTEM_PROMPT_SIMULATION, scenario_data, temperature=0.6)


def generate_report(report_context: str, report_type: str = "inspection") -> str:
    prompt = SYSTEM_PROMPT_REPORT
    user_msg = f"报告类型: {report_type}\n\n{report_context}"
    return chat(prompt, user_msg, temperature=0.5)
