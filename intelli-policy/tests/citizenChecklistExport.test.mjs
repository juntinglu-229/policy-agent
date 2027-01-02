import test from 'node:test';
import assert from 'node:assert/strict';
import {buildChecklistExport} from '../src/citizenChecklistExport.mjs';
import {OFFICIAL_GUIDANCE} from '../src/officialActionGuidance.mjs';

const national={...OFFICIAL_GUIDANCE['N27-ATTACHMENT'],id:'N27-ATTACHMENT',policy_year:2027,source_format:'official_pdf_summary'};
const base={sources:[national],selection:{kind:'versioned_policy',version_audit:{state:'national_only'}},required_facts:['purchase_date','purchase_amount'],eligibility:{required_checks:['济南地方实施细则与开始时间','个人资格与资金余额']}};
test('verified national checklist preserves limits and exact official link',()=>{
 const out=buildChecklistExport(base);
 assert.match(out,/2027年济南地方实施及个人资格尚未核实/);
 assert.ok(out.includes(national.source_url));
 for(const action of national.points)assert.ok(out.includes(action));
 assert.match(out,/实际购买日期/);assert.match(out,/济南地方实施细则与开始时间/);
});
test('never exports user question, raw personal facts, model answer, or injection',()=>{
 const secret='SYNTHETIC_PRIVATE_13800138000';
 const out=buildChecklistExport({...base,question:secret,confirmed_facts:{purchase_amount:123456789,purchase_date:'2099-09-09'},history:[secret],model_output:secret,required_facts:['purchase_date','toString',secret],eligibility:{required_checks:[secret,'实际个人资格']},sources:[{...national,title:secret,reference:secret,section:secret,retrieved_at:secret},{id:secret,source_url:'https://example.invalid/'+secret}]});
 assert.ok(!out.includes(secret));assert.ok(!out.includes('123456789'));assert.ok(!out.includes('2099-09-09'));assert.ok(!out.includes('example.invalid'));assert.match(out,/实际个人资格/);
});
test('tampered official source and unknown state cannot produce false action',()=>{
 const tampered=buildChecklistExport({...base,sources:[{...national,excerpt:'tampered',source_url:'https://example.invalid'}]});
 assert.ok(!tampered.includes('example.invalid'));assert.match(tampered,/没有可从已核来源确认/);assert.match(tampered,/暂无可导出/);
 const unknown=buildChecklistExport({...base,sources:[],selection:{kind:'versioned_policy',version_audit:{state:'current_unknown'}}});
 assert.match(unknown,/尚未核实/);assert.match(unknown,/没有可从已核来源确认/);
});

test('even exact summary bytes cannot be exported under mismatched official year or format',()=>{
 for(const source of [{...national,policy_year:2026},{...national,source_format:'official_html_summary'}]){
  const out=buildChecklistExport({...base,sources:[source]});
  assert.match(out,/没有可从已核来源确认/);assert.ok(!out.includes(national.source_url));
 }
});