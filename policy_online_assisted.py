"""Per-request, previewed policy planning. Deterministic policy answer remains authoritative."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from policy_online_guidance import MODEL, SYSTEM, canon, checked_plan, options, provider

LEDGER = Path(__file__).resolve().parent / "logs" / "assisted-budget.sqlite"
RESERVE_MICROYUAN = 10240
HARD_MAX_MICROYUAN = 1_000_000
MAX_ATTEMPTS = 10
TTL_SECONDS = 120
MAX_PENDING = 64
_lock = threading.Lock()
_previews: dict[str, dict] = {}

_privacy = re.compile(r"身份证|手机号|电话|住址|地址|姓名|我叫|住在|账号|银行卡|密码|密钥|token|api.?key|@|\b1[3-9]\d{9}\b|\b\d{15,18}[Xx]?\b|sk-[\w-]{10,}", re.I)
_terms = re.compile(r"202[5-7]年|家电|数码|智能眼镜|手机|平板|冰箱|洗衣机|空调|电视|热水器|能效|购买|领券|用券|申领|申请|发票|核销|配送|安装|签收|补贴|资格|金额|标准|范围|材料|办理|流程|暂停|截止|比较|对比|能领多少|怎么领|怎么办")


def _budget():
    try:
        value = int(os.environ.get("POLICY_ASSISTED_BUDGET_MICROYUAN", "0"))
    except ValueError:
        return 0
    return value if RESERVE_MICROYUAN <= value <= HARD_MAX_MICROYUAN else 0


def enabled():
    transport = os.environ.get("POLICY_ASSISTED_TRANSPORT", "off")
    return (os.environ.get("POLICY_ASSISTED_ENABLED") == "1" and _budget() > 0
            and (transport == "mock" or transport == "official" and os.environ.get("POLICY_ASSISTED_REAL_ENABLED") == "1"))


def local_status():
    """Describe local configuration and existing reservation state, never provider connectivity.

    This read-only endpoint does not access either key, create a ledger or contact a model.
    An explicit official configuration is not a verified provider connection.
    """
    transport=os.environ.get("POLICY_ASSISTED_TRANSPORT", "off")
    status={"state":"disabled", "transport":"none", "external_connection_verified":False,
            "confirmation_required":True, "budget_limit_micro_yuan":0, "ledger_state":"not_applicable"}
    if os.environ.get("POLICY_ASSISTED_ENABLED") != "1": return status
    if not enabled(): return {**status,"state":"invalid_config"}
    budget=_budget()
    status.update(state="mock_ready" if transport=="mock" else "official_configured_unverified",
                  transport=transport,budget_limit_micro_yuan=budget,ledger_state="available")
    if not LEDGER.exists(): return status
    try:
        db=sqlite3.connect(LEDGER.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)
        try:
            if db.execute("SELECT 1 FROM stop LIMIT 1").fetchone():status["ledger_state"]="stopped"
            elif db.execute("SELECT 1 FROM attempts WHERE state='reserved' LIMIT 1").fetchone():status["ledger_state"]="pending_settlement"
            else:
                count,reserved=db.execute("SELECT COUNT(*),COALESCE(SUM(reserve),0) FROM attempts").fetchone()
                if count>=MAX_ATTEMPTS or reserved+RESERVE_MICROYUAN>budget:status["ledger_state"]="budget"
        finally:db.close()
    except (sqlite3.Error,OSError,ValueError):status["ledger_state"]="ledger_unavailable"
    return status

def _safe_question(question):
    if len(question) > 180 or _privacy.search(question) or re.search(r"[A-Za-z0-9_.+-]{12,}", question):
        return None
    terms = list(dict.fromkeys(_terms.findall(question)))
    return "政策咨询：" + "、".join(terms[:12]) if ("补贴" in terms or len(terms) >= 2) else None


def _db():
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(LEDGER, timeout=5, isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS attempts(ticket TEXT PRIMARY KEY, digest TEXT NOT NULL, state TEXT NOT NULL, reserve INTEGER NOT NULL, actual INTEGER, created REAL NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS stop(reason TEXT NOT NULL)")
    return db


def preview(request, result):
    if not enabled():
        return {"state": "fallback", "code": "not_configured"}
    safe = _safe_question(request.question.strip())
    if safe is None:
        return {"state": "fallback", "code": "privacy_scope"}
    opts = options(result)
    context = {"question": safe, "tool_status": result["status"],
               "evidence_ids": [s["id"] for s in result.get("sources", [])],
               "allowed_user_goal": ["scope", "eligibility", "amount_estimate", "amount_rule", "procedure", "materials", "timing", "comparison", "unknown"],
               "guarded_tool_mode": opts["tool_mode"], "allowed_focus": opts["focus"], "allowed_action": opts["actions"]}
    payload = {"model": MODEL, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(context, ensure_ascii=False, sort_keys=True)}],
               "stream": False, "enable_thinking": False, "max_tokens": 256, "temperature": 0}
    wire = canon(payload).encode("utf8")
    if len(wire) > 4000:
        return {"state": "fallback", "code": "prompt_bound"}
    digest = hashlib.sha256(wire).hexdigest()
    ticket = uuid.uuid4().hex
    with _lock:
        now = time.monotonic()
        for key in list(_previews):
            if now - _previews[key]["created"] > TTL_SECONDS:
                del _previews[key]
        if len(_previews) >= MAX_PENDING:
            del _previews[next(iter(_previews))]
        _previews[ticket] = {"payload": payload, "result": result, "digest": digest, "created": now}
    return {"state": "preview", "ticket": ticket, "digest": digest, "preview_text": safe,
            "payload_preview": payload,
            "endpoint": "百炼北京官方接口" if os.environ.get("POLICY_ASSISTED_TRANSPORT") == "official" else "本机合成 mock",
            "max_reserved_micro_yuan": RESERVE_MICROYUAN, "budget_limit_micro_yuan": _budget(),
            "note": "发送下方完整载荷，含固定系统指令、所示政策词和已核公开来源索引；不发送原问题全文、个人事实、历史、附件或凭证。"}


def cancel(ticket):
    with _lock:
        return _previews.pop(ticket, None) is not None


def _admit(ticket, digest):
    db = _db()
    try:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM stop").fetchone():
            return "stopped"
        if db.execute("SELECT 1 FROM attempts WHERE ticket=?", (ticket,)).fetchone():
            return "already_attempted"
        if db.execute("SELECT 1 FROM attempts WHERE state='reserved' LIMIT 1").fetchone():
            return "pending_settlement"
        count, reserved = db.execute("SELECT COUNT(*),COALESCE(SUM(reserve),0) FROM attempts").fetchone()
        if count >= MAX_ATTEMPTS or reserved + RESERVE_MICROYUAN > _budget():
            return "budget"
        db.execute("INSERT INTO attempts VALUES(?,?,?,?,NULL,?)", (ticket, digest, "reserved", RESERVE_MICROYUAN, time.time()))
        db.commit()
        return None
    finally:
        db.rollback()
        db.close()


def _finish(ticket, state, actual=None, stop=False):
    db = _db()
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("UPDATE attempts SET state=?, actual=? WHERE ticket=?", (state, actual, ticket))
        if stop:
            db.execute("INSERT INTO stop VALUES(?)", (state,))
        db.commit()
    finally:
        db.close()


def _mock(payload, result):
    opts = options(result)
    plan = {"user_goal": "procedure", "guarded_tool_mode": opts["tool_mode"],
            "focus": opts["focus"][0] if opts["focus"] else "none", "action": opts["actions"][0]}
    return {"model": MODEL, "usage": {"prompt_tokens": 60, "completion_tokens": 28},
            "choices": [{"message": {"content": json.dumps(plan)}}]}, 200


def confirm(ticket, digest, *, transport=None):
    with _lock:
        item = _previews.pop(ticket, None)
        if not item or item["digest"] != digest:
            # Missing may mean already consumed or a restart; never promise safe retry.
            return {"state": "fallback", "code": "preview_expired"}
        if time.monotonic() - item["created"] > TTL_SECONDS:
            # This matching, unconsumed ticket was held until this locked check.
            return {"state": "fallback", "code": "preview_expired_unused"}
    if not enabled():
        return {"state": "fallback", "code": "not_configured"}
    try:
        if reason := _admit(ticket, digest):
            return {"state": "fallback", "code": reason}
    except (sqlite3.Error, OSError):
        return {"state": "fallback", "code": "ledger_unavailable"}
    try:
        key = None
        if transport is None:
            if os.environ.get("POLICY_ASSISTED_TRANSPORT") == "mock":
                transport = lambda payload, key: _mock(payload, item["result"])
            else:
                if os.environ.get("POLICY_ASSISTED_REAL_ENABLED") != "1":
                    _finish(ticket, "provider_not_authorized", stop=True)
                    return {"state": "fallback", "code": "provider_not_authorized"}
                key = os.environ.get("POLICY_ASSISTED_API_KEY")
                if not key:
                    _finish(ticket, "provider_unavailable", stop=True)
                    return {"state": "fallback", "code": "provider_unavailable"}
                transport = provider
        response, status = transport(item["payload"], key)
        if status != 200:
            raise ValueError("provider_status")
        plan, prompt_tokens, completion_tokens, _ = checked_plan(response, item["result"])
        actual = 2 * prompt_tokens + 8 * completion_tokens
        mock_mode = os.environ.get("POLICY_ASSISTED_TRANSPORT") == "mock"
        state = "mock_verified" if mock_mode else "online_verified"
        _finish(ticket, state, actual)
        return {"state": state, **plan, "note": ("本机合成建议，仅验证流程；" if mock_mode else "") + "模型仅选择目标和下一步；政策事实仍以本地证据为准。"}
    except Exception:
        try:
            _finish(ticket, "unknown_or_invalid_usage", stop=True)
        except (sqlite3.Error, OSError):
            # An unsettled durable reservation blocks further requests.
            return {"state": "fallback", "code": "pending_settlement"}
        return {"state": "fallback", "code": "unknown_or_invalid_usage"}
