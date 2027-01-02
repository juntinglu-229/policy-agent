"""Pinned non-computing local boundary review. Missing evidence never reopens a known unsafe date."""
from datetime import date
from pathlib import Path
import hashlib,hmac,json,re
SUPPLEMENT=Path(__file__).resolve().parent/'rules'/'policy_boundary_supplement.json'
SUPPLEMENT_SHA='1edc2ff7985fe778506e70897554a75821f1ca4f484fa3e96b66f903beb6c29b'
PAUSE_DATE=date(2025,12,4)  # official suspension from Dec 3, 24:00
PAUSE_SCOPE=re.compile(r'家电|数码|手机|平板|手表|手环|冰箱|洗衣机|电视|空调|热水器|电脑|灶具|油烟机|净水器|洗碗机|微波炉|电饭煲')
PAUSE_TOPIC=re.compile(r'暂停|停发|恢复(?:活动|补贴|申领)|停止(?:活动|补贴)|停补')
NATIONAL_TOPIC=re.compile(r'国家|全国|国家发改委|发改环资|财政部')
NATIONAL_SCOPE=re.compile(r'消费品|以旧换新|家电|数码|智能产品|家庭清洁机器人|燃气灶|燃气热水器|适老|节水|壁挂炉|发改环资〔2026〕1897号')
PAUSE_ACTION=re.compile(r'资格[^。！？]{0,18}(?:可领|领取|申领|核销)|(?:已领|领取|申领|领有|核销|使用)[^。！？]{0,12}资格|领券|用券|核销|申请|申领|领取|办理')
NOW_TOPIC=re.compile(r'现在|当前|目前|今天|今年|明年|最新|当下')

def load_supplement():
    try:
        raw=SUPPLEMENT.read_bytes()
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),SUPPLEMENT_SHA):return None
        d=json.loads(raw)
        return d if d.get('schema')=='policy-official-boundary-supplement/v1' else None
    except (OSError,ValueError,TypeError,AttributeError):return None

def pause_day(when):
    return type(when) is date and when.year==2025 and when>=PAUSE_DATE

def _dated_pause_action(question):
    from nodes.policy_purchase_date_candidate import _find_dates
    return bool(PAUSE_ACTION.search(question) and any(x['valid'] and pause_day(x['date']) for x in _find_dates(question)))

def pause_route(question,facts):
    if not PAUSE_SCOPE.search(question+' '+str(facts.get('product_category') or '')):return False
    if PAUSE_TOPIC.search(question):return True
    from nodes.policy_purchase_date_candidate import parse_purchase_date
    # Explicit dated qualification/redemption inquiry is a documentary
    # action date, never a confirmed purchase date. Cite the pause rather
    # than returning the old pre-pause claim flow.
    if _dated_pause_action(question):return True
    d=parse_purchase_date(facts.get('purchase_date'),question)
    if d.get('needs_clarification') or not d.get('value'):return False
    try:return pause_day(date.fromisoformat(d['value']))
    except (ValueError,TypeError):return False

def historical_pause_request(question,facts):
    return (_dated_pause_action(question) or not NOW_TOPIC.search(question)) and pause_route(question,facts)

def pause_metadata():
    reg=load_supplement()
    if not reg:return None
    r=reg['records']['J25-PAUSE']
    text='\n'.join(reg['clauses']['P25-PAUSE']['facts'])
    return {**{k:r[k] for k in ('title','reference','published','issuer','source_url','source_sha256','retrieved_at')},'excerpt':text,'excerpt_sha256':hashlib.sha256(text.encode('utf8')).hexdigest()}


PAUSE_EXPLANATION='2025年12月3日24时后活动暂停；此前已领取资格仅能在有效期内核销。未核验原资格或后续恢复公告，不自动计算金额。'
MISSING_EXPLANATION='晚期购买日期缺少已核验的补充边界来源，不能沿用历史规则自动测算。'
