import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isReviewedHistoricalEstimate as valid } from '../src/policyEstimateView.mjs';
const base={subsidy:1000,eligible:null,policy_provenance:{status:'reviewed_historical_estimate',scope:'archived_arithmetic_only'}};
test('reviewed historical amount',()=>assert.equal(valid(base),true));
test('unknown is not zero',()=>assert.equal(valid({...base,subsidy:null}),false));
test('unverified status rejected',()=>assert.equal(valid({...base,policy_provenance:{status:'unavailable'}}),false));
test('old saved estimate rejected',()=>assert.equal(valid({subsidy:1000,eligible:true}),false));
test('untrusted eligibility rejected',()=>assert.equal(valid({...base,eligible:true}),false));
test('malformed amount rejected',()=>{for(const subsidy of [NaN,Infinity,-1,'1000'])assert.equal(valid({...base,subsidy}),false)});

