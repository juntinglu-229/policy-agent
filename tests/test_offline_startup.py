"""A fresh process must serve historical evidence without importing the Agent stack."""
import os
import subprocess
import sys
import shutil
import socket
import re
import pytest
from pathlib import Path


def test_windows_powershell_script_has_utf8_bom():
    script = Path(__file__).resolve().parents[1] / 'start-evidence.ps1'
    assert script.read_bytes().startswith(b'\xef\xbb\xbf')


def test_offline_evidence_mode_uses_no_agent_or_model():
    code = """
import app, sys
from fastapi.testclient import TestClient
assert 'agent' not in sys.modules
with TestClient(app.app) as client:
    health = client.get('/api/health').json()
    assert health['mode'] == 'offline_evidence' and health['status'] == 'healthy'
    assert health['agent_ready'] is False and health['kb_ready'] is False
    answer = client.post('/api/answer', json={'question': '2025年家电补贴范围？'})
    assert answer.status_code == 200 and answer.json()['historical_amount'] is None
    unavailable = client.post('/api/query', json={'question': '合成问题'})
    assert unavailable.status_code == 503 and '离线证据模式' in unavailable.json()['detail']
    stream = client.get('/api/stream_query', params={'question': '合成问题'})
    assert stream.status_code == 503 and '离线证据模式' in stream.json()['detail']
assert all(name not in sys.modules for name in ('agent','bge_embeddings','faiss','langchain_community.vectorstores','sentence_transformers'))
print('OFFLINE_EVIDENCE_OK')
"""
    env = os.environ.copy()
    env['POLICY_AGENT_MODE'] = 'evidence'
    result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).resolve().parents[1],
                            env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
    assert result.returncode == 0, result.stderr
    assert 'OFFLINE_EVIDENCE_OK' in result.stdout


def test_evidence_launcher_checks_core_pdf_dependency_and_owns_cleanup():
    script=(Path(__file__).resolve().parents[1]/'start-evidence.ps1').read_text(encoding='utf-8-sig')
    assert 'import app, uvicorn, pymupdf' in script
    assert "'offline_evidence'" in script and 'OwningProcess -eq $server.Id' in script
    assert '$server.Kill()' in script and '$server.WaitForExit(5000)' in script
    assert 'StartupTimeoutSeconds' in script


def _temporary_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]

def _windows_launcher(path,port,timeout,env=None):
    powershell=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    return subprocess.run([str(powershell),'-NoProfile','-ExecutionPolicy','Bypass','-File',str(path),'-Port',str(port),'-NoBrowser','-StartupTimeoutSeconds',str(timeout)],cwd=path.parent,env=env,capture_output=True,timeout=25)

def _closed_port(port):
    # Probe only localhost in a fresh process, so suite-level external socket guards stay enabled.
    result=subprocess.run([sys.executable,'-c','import socket,sys; s=socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(("127.0.0.1",int(sys.argv[1]))) else 1)',str(port)],capture_output=True,timeout=5)
    return result.returncode==0

@pytest.mark.skipif(sys.platform!='win32',reason='Windows PowerShell launcher')
def test_missing_core_pdf_parser_fails_real_launcher_without_child(tmp_path):
    hook=tmp_path/'sitecustomize.py';hook.write_text("import sys,importlib.abc\nclass Missing(importlib.abc.MetaPathFinder):\n def find_spec(self,fullname,path=None,target=None):\n  if fullname in {'pymupdf','fitz'}:raise ModuleNotFoundError('synthetic missing core PDF parser')\nsys.meta_path.insert(0,Missing())\n",encoding='utf-8')
    env=os.environ.copy();env['PYTHONPATH']=str(tmp_path);port=_temporary_port()
    result=_windows_launcher(Path(__file__).resolve().parents[1]/'start-evidence.ps1',port,3,env)
    assert result.returncode!=0 and b'synthetic missing core PDF parser' in result.stderr and _closed_port(port)

@pytest.mark.skipif(sys.platform!='win32',reason='Windows PowerShell launcher')
def test_unhealthy_child_timeout_is_closed_real_launcher(tmp_path):
    launcher=tmp_path/'start-evidence.ps1';shutil.copy2(Path(__file__).resolve().parents[1]/launcher.name,launcher)
    (tmp_path/'app.py').write_text("from fastapi import FastAPI,Response\napp=FastAPI()\n@app.get('/api/health')\ndef health(): return Response(status_code=503)\n",encoding='utf-8')
    dist=tmp_path/'intelli-policy'/'dist';dist.mkdir(parents=True);(dist/'index.html').write_text('synthetic',encoding='utf-8')
    port=_temporary_port();result=_windows_launcher(launcher,port,3)
    try:
        assert result.returncode!=0 and re.search(rb'PID (\d+)',result.stdout) and _closed_port(port)
    finally:
        # If the regression returns, only a PID printed by our launcher and still owning this fixture port may be stopped.
        if not _closed_port(port):
            match=re.search(rb'PID (\d+)',result.stdout)
            if match:
                child=int(match.group(1));powershell=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
                cleanup=f"$x=Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue; $p=Get-CimInstance Win32_Process -Filter 'ProcessId={child}'; if($x.OwningProcess -eq {child} -and $p.CommandLine -match 'uvicorn.*{port}'){{Stop-Process -Id {child}}}"
                subprocess.run([str(powershell),'-NoProfile','-Command',cleanup],capture_output=True,timeout=10)
