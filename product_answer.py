"""Evidence-bound presentation for the local historical product preview."""
from __future__ import annotations

import re
from nodes.policy_purchase_date_candidate import parse_purchase_date

FIELDS = ("product_category", "purchase_date", "energy_level", "purchase_amount")
LABELS = {"product_category": "产品品类", "purchase_date": "购买日期", "energy_level": "能效等级", "purchase_amount": "优惠后成交价"}
CATEGORIES = (
    ("电冰箱", r"冰箱|冰柜|冷柜"), ("洗衣机", r"洗衣机"),
    ("电视机", r"电视"), ("空调", r"空调"), ("热水器", r"热水器"),
    ("电脑", r"电脑|笔记本"), ("家用灶具", r"灶具|燃气灶"),
    ("吸油烟机", r"油烟机"), ("净水器", r"净水器"),
    ("洗碗机", r"洗碗机"), ("微波炉", r"微波炉"),
    ("电饭煲", r"电饭煲|电饭锅"),
)


def candidate_facts(question: str) -> dict:
    """Hints for confirmation, never authoritative purchase facts."""
    facts = {}
    parsed = parse_purchase_date(None, question)
    if parsed["value"] and not parsed["needs_clarification"]:
        facts["purchase_date"] = parsed["value"]
    energy = re.findall(r"([一二12])级(能效|水效)", question)
    if len(set(energy)) == 1:
        digit, kind = energy[0]
        facts["energy_level"] = {"一": "1", "二": "2"}.get(digit, digit) + "级" + kind
    categories = [name for name, pattern in CATEGORIES if re.search(pattern, question)]
    if len(categories) == 1:
        facts["product_category"] = categories[0]
    amounts = re.findall(r"(?:优惠后成交价|最终成交价|实际成交价|发票价)[^\d]{0,5}(\d{2,7})(?:元)?", question)
    if len(set(amounts)) == 1:
        facts["purchase_amount"] = int(amounts[0])
    return facts



def presentation(evidence: dict, *, required=(), intent):
    if required:
        fields="、".join(LABELS[x] for x in required)
        return {"kind":"missing","title":"请确认购买条件","body":f"还需确认：{fields}。候选信息不是已确认事实，确认前不计算金额。","next":"在条件卡核对事实后重新测算。"}
    if evidence.get("status")=="historical_estimate" and evidence.get("historical_amount") is not None:
        f=evidence.get("formula") or {}
        return {"kind":"estimate","title":"已核验归档的历史算例","body":f"{evidence['summary']} 计算依据：成交价 {f['input_price']:g} 元 × {f['nominal_rate']*100:g}%，单件上限 {f['cap']:g} 元，历史结果 {evidence['historical_amount']:g} 元。","next":"实际申领资格和现行政策仍需官方核验。"}
    if evidence.get("follow_up"):
        names="、".join(x["label"] for x in evidence['follow_up'])
        return {"kind":"missing","title":"需补齐或核对购买条件","body":f"{evidence['summary']} 待核对：{names}。","next":"核对后重新测算。"}
    if intent=="documents" and evidence.get("sources") and evidence.get("source_integrity",{}).get("status")=="verified_archive_extracts":
        text="\n\n".join(f"【{x['reference']} · 第{x['page']}页】\n{x['excerpt']}" for x in evidence['sources'])
        return {"kind":"documents","title":"已核验历史归档原文","body":evidence['summary']+"\n\n"+text,"next":"核对对应原文与现行官方文件。"}
    return {"kind":"unknown","title":"目前缺少可核验结论","body":evidence['summary'],"next":"明确政策对象或提供官方原件；不推断当前资格。"}
