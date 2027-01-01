import test from 'node:test';
import assert from 'node:assert/strict';
import {citizenActionChecklist} from '../src/citizenActionChecklist.mjs';

test('unverified source cannot create a historical action',()=>{
 const list=citizenActionChecklist({sources:[{id:'D4',excerpt:'合成流程',source_sha256:'x'}],required_facts:['purchase_date'],eligibility:{required_checks:['实际个人资格']}});
 assert.deepEqual(list.verified,[]);
 assert.deepEqual(list.missing,['实际购买日期']);
 assert.deepEqual(list.official,['实际个人资格']);
});

test('missing or malformed material is never invented',()=>{
 assert.deepEqual(citizenActionChecklist({sources:[],required_facts:['not_a_field'],eligibility:{required_checks:[]}}),{verified:[],missing:[],official:[]});
});
