import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import {officialActions,OFFICIAL_GUIDANCE} from '../src/officialActionGuidance.mjs';
import {citizenActionChecklist} from '../src/citizenActionChecklist.mjs';
const regs=['../../rules/policy_web_2026.json','../../rules/policy_boundary_supplement.json'].map(x=>JSON.parse(fs.readFileSync(new URL(x,import.meta.url),'utf8')));
const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
function source(id){for(const reg of regs){const c=reg.clauses[id];if(!c)continue;const r=reg.records[c.record],excerpt=c.facts.join('\n');return {id,source_sha256:r.source_sha256,source_url:r.source_url,excerpt,excerpt_sha256:hash(excerpt)}}throw Error(id);}
function result(ids,state='historical_2026',role='historical_evidence'){return {selection:{kind:'versioned_policy',version_audit:{state,sources:ids.map(source_id=>({source_id,role}))}},sources:ids.map(source),required_facts:[],eligibility:{required_checks:['当前个人资格待核实']}}}
test('all eight official short points pin exact registry bytes',()=>{for(const k of Object.keys(OFFICIAL_GUIDANCE)){assert.ok(officialActions(source(k)).length>=2)}});
test('wrong excerpt, URL or either hash never creates action',()=>{const s=source('V26-CLAIM');for(const k of ['excerpt','source_url','source_sha256','excerpt_sha256'])assert.deepEqual(officialActions({...s,[k]:'tampered'}),[])});
test('2026 claim sequence is eligibility and channel check, voucher then redemption',()=>{const c=citizenActionChecklist(result(['V26-CLAIM','V26-DEADLINE']));assert.equal(c.verified.length,5);assert.match(c.verified[0].text,/历史.*爱山东.*领券/);assert.match(c.verified[1].text,/有效期/);assert.match(c.verified[2].text,/支付核销/);assert.match(c.verified[3].text,/2026年12月31日/);assert.match(c.verified[4].text,/2027年1月15日/);assert.deepEqual(c.official,['当前个人资格待核实'])});
test('old context must not suggest old actions as now actionable',()=>{for(const st of ['current_unknown','year_confirmation_required','year_conflict','unsupported_year','source_unavailable'])assert.deepEqual(citizenActionChecklist(result(['V26-DEADLINE'],st,'historical_context')).verified,[])});
test('threshold retains conflicting 6000 wording and no automatic qualification',()=>{const c=citizenActionChecklist(result(['V26-SCOPE','V26-END-SCOPE'],'boundary_conflict')).verified;assert.ok(c.some(x=>/恰好6000元.*不能自动判断金额或资格/.test(x.text)))});
test('national notice remains national and does not infer Jinan eligibility',()=>{const c=citizenActionChecklist(result(['N27-NOTICE','N27-ATTACHMENT'],'national_context','national_context')).verified;assert.ok(c.some(x=>/国家层面支持重点/.test(x.text)));assert.ok(c.some(x=>/不确认济南地方渠道、个人资格或金额/.test(x.text)));assert.ok(c.some(x=>/不据附件推断济南/.test(x.text)))});
test('tampered optional audit relationships do not crash and exact source still determines guidance',()=>{const x=result(['V26-CLAIM']);x.selection.version_audit.sources='invalid';assert.equal(citizenActionChecklist(x).verified.length,3)});

test('malformed source entries never produce action or throw',()=>{const x=result(['V26-CLAIM']);x.sources=[null,'tampered',...x.sources];assert.equal(citizenActionChecklist(x).verified.length,3)});
