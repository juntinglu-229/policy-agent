"""Owned, loopback-only delivery launcher. No model provider or credential access."""
import os
import sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root))
for key in ("POLICY_ASSISTED_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(key,None)
os.environ.update(POLICY_AGENT_MODE="online_assisted", POLICY_ASSISTED_ENABLED="1",
                  POLICY_ASSISTED_TRANSPORT="mock", POLICY_ASSISTED_REAL_ENABLED="0",
                  POLICY_ASSISTED_BUDGET_MICROYUAN="102400")
port=int(sys.argv[1])
token=sys.argv[2]
if not 1024<=port<=65535 or len(token)!=32 or any(c not in "0123456789abcdef" for c in token):
    raise ValueError("invalid local launcher arguments")
import policy_online_assisted as assisted
import policy_online_guidance as guidance
assisted.LEDGER=root/"logs"/("delivery-mock-"+token+".sqlite")
def blocked(*args,**kwargs):
    raise RuntimeError("external provider forbidden by delivery launcher")
assisted.provider=blocked
guidance.provider=blocked
guidance.guide=blocked
import uvicorn
uvicorn.run("app:app", host="127.0.0.1",port=port)
