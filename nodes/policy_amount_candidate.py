import math,re
ALIASES={"冰箱":"电冰箱","电视":"电视机","灶具":"家用燃气灶（含集成灶）","扫地机器人":"扫地机器人（含洗地机）","洗地机":"扫地机器人（含洗地机）","家用灶具":"家用燃气灶（含集成灶）","集成灶":"家用燃气灶（含集成灶）","运动相机":"运动相机（含云台相机、全景相机）"}
_NUM=r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_MONEY=re.compile(r"(?:[¥￥]\s*("+_NUM+r")|(?<![\d.])("+_NUM+r")\s*(?:元|块钱|块))")
def parse_amount(params,question):
    raw=params.get("purchase_amount")
    if raw is not None:
        try:
            if isinstance(raw,bool):return None
            value=float(str(raw).replace(",",""))
            return value if math.isfinite(value) and value>=0 else None
        except (TypeError,ValueError):return None
    values={float((m.group(1) or m.group(2)).replace(",","")) for m in _MONEY.finditer(question or "")}
    return next(iter(values)) if len(values)==1 else None
