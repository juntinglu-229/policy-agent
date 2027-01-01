"""Extra citizen-facing clauses from the same SHA-pinned historical PDFs only."""
import re
import policy_provenance as prov
SPEC={
 'appliance':{'A5':(4,5,'第五条补贴资格核销','第六条','资格核销'), 'A6':(5,5,'第六条废旧家电回收','第七条','废旧家电回收'), 'A7F':(6,6,'（5）销售发票：',None,'销售发票要求')},
 'digital':{'D5':(4,4,'第五条补贴资格核销','第六条','资格核销'), 'D6F':(6,6,'（5）销售发票：','第七条','销售发票要求'), 'D6A':(5,6,'（3）拆封、开机并激活：','（4）签收确认','拆封、开机并激活')},
}
_DIM_IDS={'redemption':{'appliance':['A5'],'digital':['D5']},'recycling':{'appliance':['A6']},'invoice':{'appliance':['A7F'],'digital':['D6F']},'activation':{'digital':['D6A']},'materials':{'appliance':['A7F'],'digital':['D6A','D6F']}}
_DIM_MARKERS={'资格核销':'redemption','废旧家电回收':'recycling','销售发票':'invoice','拆封开机激活':'activation','材料要求与资格领取流程':'materials'}
def extension_dimension(question):
    m=re.search(r'\n本机检索对象：[^\n]+；检索维度：([^\n]+)$',question)
    return _DIM_MARKERS.get(m.group(1)) if m else None

def retrieve_extended(question,family):
    dim=extension_dimension(question)
    ids=_DIM_IDS.get(dim,{}).get(family,[])
    if not ids:return []
    # Existing exact archive hashes and official references are reused. No outside data.
    if family=='appliance':path,sha,title,ref,issuer,published=prov.ARCHIVE_PATH,prov.ARCHIVE_SHA,'关于印发《济南市2025年家电以旧换新补贴实施细则》的通知','济商务字〔2025〕5号','济南市商务局等四部门','2025-01-20'
    else:
        from policy_evidence import DIGITAL_ARCHIVE_PATH,DIGITAL_SHA
        path,sha,title,ref,issuer,published=DIGITAL_ARCHIVE_PATH,DIGITAL_SHA,'关于印发《济南市2025年手机、平板、智能手表（手环）购新补贴实施细则》的通知','济商务字〔2025〕6号','济南市商务局等五部门','2025-01-23'
    try:
        import pymupdf as fitz
        raw=path.read_bytes()
        if prov.sha(raw)!=sha:return []
        rows=[]
        with fitz.open(stream=raw,filetype='pdf') as doc:
            for sid in ids:
                page,page_end,start,end,clause=SPEC[family][sid]
                text=re.sub(r'—\d+—','', ''.join(re.sub(r'\s+','',doc[i-1].get_text()) for i in range(page,page_end+1)))
                a=text.find(start);b=text.find(end,a+len(start)) if end and a>=0 else len(text)
                if a<0 or (end and b<0):continue
                excerpt=text[a:b].strip()
                if not excerpt or not excerpt.endswith('。'):continue
                rows.append({'id':sid,'title':title,'reference':ref,'issuer':issuer,'published':published,'page':page,'page_end':page_end,'clause':clause,'excerpt':excerpt,'source_sha256':sha,'validity':'historical_archive_only','matched_terms':[dim],'retrieval_score':1})
        return rows
    except (OSError,ValueError,RuntimeError,KeyError):return []
