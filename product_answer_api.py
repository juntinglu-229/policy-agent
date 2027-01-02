"""Local product answer contract; no external provider or live eligibility."""
from __future__ import annotations
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from product_answer import FIELDS, LABELS, candidate_facts, presentation
from nodes.policy_purchase_date_candidate import parse_purchase_date
from policy_evidence import answer_evidence
from policy_answer_selection import classify, select_plan, selected_sources, render_selected

class ConfirmedFacts(BaseModel):
    model_config=ConfigDict(extra="forbid")
    product_category: str | None=Field(default=None,max_length=100,strict=True)
    purchase_date: str | None=Field(default=None,max_length=40,strict=True)
    energy_level: str | None=Field(default=None,max_length=40,strict=True)
    purchase_amount: float | None=Field(default=None,allow_inf_nan=False,strict=True,gt=0)

class ProductAnswerRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    question: str=Field(min_length=1,max_length=2048,strict=True)
    mode: Literal['auto','estimate','documents']='auto'
    facts: ConfirmedFacts | None=None

class ProductAnswerResponse(BaseModel):
    status: str
    intent: Literal['estimate','documents']
    mode: Literal['estimate','documents']
    candidate_facts: dict
    confirmed_facts: dict
    required_facts: list[str]
    question: str
    summary: str
    presentation: dict
    sources: list[dict]
    follow_up: list[dict]
    inputs: dict
    historical_amount: int | float | None
    formula: dict | None
    eligibility: dict
    validity: dict
    limitations: list[str]
    operations: list[dict]
    next_step: str
    evidence: dict
    selection: dict
    online_guidance: dict | None=None


def _intent(question, mode, facts, classified):
    # Documentary questions remain documentary even when the legacy UI supplied
    # estimate based on the word “金额”. Never calculate a digital or mixed case.
    if mode=='documents' or classified['comparison'] or classified['other'] or classified['groups']==['digital'] or len(classified['groups'])>1:
        return 'documents'
    dims=classified['dimensions']
    # A transaction amount question containing invoice/date wording remains an estimate,
    # so the existing date gate cannot be bypassed by the new documentary intents.
    if mode=='estimate' and classified['personal'] and re.search(r'能领多少|可领多少|补贴多少|多少钱',question) and not re.search(r'发票(?:怎么开|抬头|要求)|怎么核销|回收要求|激活要求|需要什么材料',question):return 'estimate'
    if any(k in dims for k in ('redemption','recycling','invoice','activation','materials')):return 'documents'
    if dims and not classified['personal'] and not (facts and mode=='estimate' and not any(k in dims for k in ('scope','procedure','qualification'))):
        return 'documents'
    if mode=='estimate' or classified['personal'] or (mode=='auto' and facts and not dims):return 'estimate'
    return 'documents'


def build_product_answer(request: ProductAnswerRequest):
    question=request.question.strip()
    if not question: raise ValueError('请输入政策问题')
    facts=request.facts.model_dump(exclude_none=True) if request.facts else {}
    facts={k:(v.strip() if isinstance(v,str) else v) for k,v in facts.items() if not isinstance(v,str) or v.strip()}
    from policy_year_version import build_version_answer
    from policy_version_audit import attach_version_audit
    request_facts=dict(facts)
    versioned=build_version_answer(question,facts)
    if versioned is not None:return attach_version_audit(versioned,question,request_facts)
    hints=candidate_facts(question)
    classified=classify(question,facts)
    intent=_intent(question,request.mode,facts,classified)
    selection={"kind":"estimate","groups":classified["groups"],"dimension":None,"expected_ids":[],"retrieval_query":question}
    required=[]
    if intent=='estimate':
        required=[k for k in FIELDS if k not in facts]
        date_result=parse_purchase_date(facts.get('purchase_date'),question)
        if date_result['needs_clarification'] or not date_result['value']:
            if 'purchase_date' not in required: required.append('purchase_date')
            # Unsafe stale date is not a confirmed fact for this request.
            facts.pop('purchase_date',None)
        # Without all confirmed facts the calculation must not execute. Document lookup
        # gives auditable historical sources without accidentally elevating text hints.
        evidence=answer_evidence(question,'documents',{}) if required else answer_evidence(question,'estimate',facts)
    else:
        selection=select_plan(question,classified)
        evidence=answer_evidence(selection['retrieval_query'],'documents',{})
    if intent=='estimate' and not required and evidence.get('follow_up'):
        required=[k for k in FIELDS if any(x.get('field')==k for x in evidence['follow_up'])]
    view=presentation(evidence,required=required,intent=intent)
    status='confirmation_required' if required else evidence['status']
    # A route-level envelope is not an audit envelope. Keep original audit untouched,
    # including the exact mode it was run in. Do not falsely label candidates confirmed.
    if intent=='documents':
        rows=selected_sources(evidence,selection)
        view,complete,missing=render_selected(evidence,selection,rows)
        selection={**selection,'selected_ids':[x['id'] for x in rows],'missing_ids':missing,'complete':complete}
        status='archive_only' if complete else ('no_relevant_archive' if not rows and evidence.get('status')=='no_relevant_archive' else 'unverified_answer')
    else:
        # The response should show only scope/rate sources for an appliance estimate; the original complete evidence remains untouched for replay.
        rows=[s for s in evidence.get('sources',[]) if s.get('id') in {'A1','A2'}]
    sources=[{**x,'source_id':x['id']} for x in rows if x.get('id') and x.get('reference') and x.get('page') and x.get('source_sha256')]
    if required:
        follow=[{'field':k,'label':LABELS[k],'state':'confirmation_required','question':f'请确认{LABELS[k]}'} for k in required]
        inputs={k:{'label':LABELS[k],'value':facts.get(k),'state':'confirmation_required' if k in required else 'confirmed_by_request'} for k in FIELDS}
        operations=[{'operation':'用户确认事实','status':'blocked','detail':'候选未作为明确事实，未运行测算。'},*evidence['operations']]
    else:
        follow=evidence['follow_up'];inputs=evidence['inputs'];operations=evidence['operations']
    response={'status':status,'intent':intent,'mode':intent,'candidate_facts':hints,'confirmed_facts':facts,'required_facts':required,'question':question,'summary':view['body'],'presentation':view,'sources':sources,'follow_up':follow,'inputs':inputs,'historical_amount':evidence['historical_amount'] if not required else None,'formula':evidence['formula'] if not required else None,'eligibility':evidence['eligibility'],'validity':evidence['validity'],'limitations':evidence['limitations'],'operations':operations,'next_step':view['next'],'evidence':evidence,'selection':selection}
    return attach_version_audit(response,question,request_facts)
