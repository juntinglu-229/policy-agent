"""Public anonymous receipt verification must fail closed even with Python -O."""
import json,shutil,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'eval/online/verify_public_receipt.py'


def run(*args):
    return subprocess.run([sys.executable,'-B',*map(str,args)],cwd=ROOT,capture_output=True,text=True,timeout=15)


def test_normal_verifier_reports_real_aggregate():
    r=run(SCRIPT)
    assert r.returncode==0,r.stderr
    assert json.loads(r.stdout)['attempted']==16
    assert json.loads(r.stdout)['new_v2_semantic_pass']==12


def test_optimized_cli_and_import_refuse_without_totals():
    for args in [('-O',SCRIPT),('-O','-c','import eval.online.verify_public_receipt as v; print(v.verify())')]:
        r=run(*args)
        assert r.returncode!=0
        assert r.stdout.strip()==''
        assert 'verification refused' in r.stderr


def test_tampered_receipt_cannot_report_pass(tmp_path):
    for f in (SCRIPT,SCRIPT.parent/'three-day-gold.jsonl',SCRIPT.parent/'user-goal-gold-v2.jsonl',SCRIPT.parent/'public-receipt-20270102.json'):
        shutil.copyfile(f,tmp_path/f.name)
    tampered=tmp_path/'public-receipt-20270102.json'
    data=json.loads(tampered.read_text(encoding='utf8'))
    data['records'][4]['business_projection']['historical_amount']=123456
    tampered.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    r=run(tmp_path/SCRIPT.name)
    assert r.returncode!=0 and r.stdout.strip()==''
