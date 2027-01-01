"""Conservative local intent and source selection; no synthesized policy claims."""
from __future__ import annotations
import re
from product_answer import CATEGORIES

_APPLIANCE = re.compile(r"家电|电器|能效|水效|" + "|".join(pattern for _,pattern in CATEGORIES))
_DIGITAL = re.compile(r"数码|手机|智能手表|手表|手环|平板")
_OTHER = re.compile(r"汽车|新能源车|住房|购房|医疗|医保|就业|教育|矿产|护照")
_COMPARE = re.compile(r"对比|比较|区别|差异|分别|两类.*(?:一样|不同)")
_DIMENSIONS = {
    'scope': re.compile(r"范围|覆盖|包括|哪(?:些|几)(?:种|类|款|项|个)?(?:产品|商品|型号|品类|类别|家电|数码)|品类|类别|目录|适用(?:产品|商品|型号)|产品清单"),
    'amount': re.compile(r"标准|比例|上限|金额|多少钱|补贴多少|百分比|额度|价格限制|最高|封顶|能领多少|可领多少"),
    'procedure': re.compile(r"办理|流程|申请|领取|(?:怎么|如何|怎样|怎么才能)操作|在哪|在哪里|渠道|平台|实名|核销|步骤|操作方式|使用期限"),
    'qualification': re.compile(r"资格|条件|能不能参加|是否符合|适用人群|谁能|谁可以|参与要求|过期|失效|领取几次|有效期|退货"),
}
_EXTENSIONS={'redemption':re.compile(r"核销|支付立减|门店|电商|网上买|线下买"),'recycling':re.compile(r"交旧|旧机|废旧|回收"),'invoice':re.compile(r"发票|开票|票据|抬头|价税"),'activation':re.compile(r"激活|拆封|开机|SIM卡|WiFi|IMEI",re.I),'materials':re.compile(r"材料|证件|身份证|凭证|要带|带什么")}
_IDS={'appliance':{'scope':'A1','amount':'A2','procedure':'A4','qualification':'A4','redemption':'A5','recycling':'A6','invoice':'A7F'},'digital':{'scope':'D1','amount':'D2','procedure':'D4','qualification':'D4','redemption':'D5','invoice':'D6F','activation':'D6A'}}
_OBJECT_LABEL={'appliance':'家电','digital':'数码'}
_DIM_LABEL={'scope':'补贴范围','amount':'补贴标准','procedure':'资格领取流程','qualification':'资格领取流程','redemption':'资格核销','recycling':'废旧家电回收','invoice':'销售发票','activation':'拆封开机激活','materials':'材料要求与资格领取流程'}


def classify(question, facts):
    groups=[]
    # Longest compound names first: a tablet computer is one digital product.
    subject=re.split(r'(?:不是|不买)[^，,。]+[，,](?:是|换成|改成)',question,maxsplit=1)[-1]
    appliance_text=re.sub(r'平板电脑|平板计算机','平板',subject)
    if _APPLIANCE.search(appliance_text):groups.append('appliance')
    if _DIGITAL.search(subject):groups.append('digital')
    # Only explicit product fact may supply missing subject, never override a named subject.
    if not groups and facts.get('product_category'):
        category=facts['product_category']
        if _DIGITAL.search(category):groups.append('digital')
        elif _APPLIANCE.search(category):groups.append('appliance')
    dims=[k for k,v in _DIMENSIONS.items() if v.search(question)]
    # Process and qualification point to a single reviewed clause; retain the more specific label.
    if 'procedure' in dims and 'qualification' in dims:
        actual_procedure=re.search(r'办理|流程|申请|如何领取|怎么领取|(?:怎么|如何|怎样|怎么才能)操作|在哪|渠道|平台|核销|步骤|操作方式|使用期限',question)
        dims.remove('qualification' if actual_procedure else 'procedure')
    extensions=[k for k,rx in _EXTENSIONS.items() if rx.search(question)]
    # Purchase-price phrases in calculation requests must not become invoice/material tasks.
    if 'invoice' in extensions and re.search(r'发票价|发票金额',question) and not re.search(r'抬头|怎么开|开票要求|发票要求|发票写|票据要求',question):extensions.remove('invoice')
    specific=[k for k in extensions if k!='materials']
    if specific:dims=specific
    elif 'materials' in extensions:dims=['materials']
    comparison=bool(_COMPARE.search(question))
    personal=bool(re.search(r"(?:我|本人).*(?:买|购|领|算)|测算|试算|算一下|重算|能领多少|可领多少|补贴多少.*(?:我|买|购)|(?:买|购买|实际成交价|优惠后成交价).*(?:多少钱|补贴|金额)",question))
    return {'groups':groups,'dimensions':dims,'comparison':comparison,'personal':personal,'other':bool(_OTHER.search(question))}


def select_plan(question, classification):
    groups=classification['groups'];dims=classification['dimensions'];comparison=classification['comparison']
    if classification['other'] or not groups or (comparison and len(groups)!=2) or (not comparison and len(groups)!=1) or len(dims)>1:
        return {'kind':'ambiguous','groups':groups,'dimension':None,'expected_ids':[],'reason':'问题类别或询问维度不唯一，不能从相近条款推断。','retrieval_query':question}
    if not dims:
        if comparison:return {'kind':'ambiguous','groups':groups,'dimension':None,'expected_ids':[],'reason':'比较缺少明确的共同维度。','retrieval_query':question}
        return {'kind':'related','groups':groups,'dimension':None,'expected_ids':[],'reason':'仅检索到相关归档，具体询问维度尚未确定。','retrieval_query':question+'\n本机检索对象：'+_OBJECT_LABEL[groups[0]]}
    dim=dims[0]
    if dim=='materials':
        expected=sum((['A4','A7F'] if g=='appliance' else ['D4','D6A','D6F'] for g in groups),[])
        return {'kind':'partial','groups':groups,'dimension':dim,'expected_ids':expected,'reason':'只能核实部分历史办理、票据与激活要求，不能作为完整申请材料清单。','retrieval_query':question+'\n本机检索对象：'+'、'.join(_OBJECT_LABEL[g] for g in groups)+'；检索维度：'+_DIM_LABEL[dim]}
    if any(dim not in _IDS[g] for g in groups):
        return {'kind':'ambiguous','groups':groups,'dimension':dim,'expected_ids':[],'reason':'所问对象的该项要求没有本地已审阅归档依据，不能推断。','retrieval_query':question}
    expected=[_IDS[g][dim] for g in groups]
    if dim=='redemption' and re.search(r'名单|哪家|具体门店|门店地址|商户地址',question):
        return {'kind':'partial','groups':groups,'dimension':dim,'expected_ids':expected,'reason':'只能核实历史文件规定的参与门店或电商渠道；没有具体店名、地址或当期名单。','retrieval_query':question+'\n本机检索对象：'+'、'.join(_OBJECT_LABEL[g] for g in groups)+'；检索维度：'+_DIM_LABEL[dim]}
    return {'kind':'compare' if comparison else 'focused','groups':groups,'dimension':dim,'expected_ids':expected,'reason':'按业务对象及同一询问维度检索已审阅归档。','retrieval_query':question+'\n本机检索对象：'+'、'.join(_OBJECT_LABEL[g] for g in groups)+'；检索维度：'+_DIM_LABEL[dim]}


def selected_sources(evidence,plan):
    # Preserve source record exactly; do not tamper with original audit envelope.
    if evidence.get('source_integrity',{}).get('status')!='verified_archive_extracts':return []
    rows=[s for s in evidence.get('sources',[]) if s.get('id') and s.get('reference') and s.get('page') and s.get('excerpt') and s.get('source_sha256')]
    if plan['kind']=='ambiguous':return []
    if plan['kind']=='related':
        prefix='A' if plan['groups']==['appliance'] else 'D'
        return [s for s in rows if s['id'].startswith(prefix)]
    by_id={s['id']:s for s in rows}
    return [by_id[x] for x in plan['expected_ids'] if x in by_id]


def render_selected(evidence,plan,rows):
    required=plan['expected_ids']; missing=[x for x in required if x not in {s['id'] for s in rows}]
    excerpts='\n\n'.join(f"【{s['reference']} · 第{s['page']}"+(f"–{s['page_end']}" if s.get('page_end') and s['page_end']!=s['page'] else '')+f"页 · {s['clause']}】\n{s['excerpt']}" for s in rows)
    end='这些内容仅说明已核验历史归档，不代表当前政策有效或个人具备申请资格。'
    if plan['kind']=='ambiguous':
        return {'kind':'unknown','title':'需要明确政策对象与询问维度','body':plan['reason'],'next':'明确家电或数码，以及范围、补贴标准或资格办理流程。'},False,missing
    if missing or not rows:
        body='缺少所问维度的完整、可核验证据，不能给出确定结论。'+('\n\n已有侧原文：\n'+excerpts if excerpts else '')+'\n'+end
        return {'kind':'unknown','title':'依据不足，无法核验完整结论','body':body,'next':'补充对应正式归档原件，再核对双方相同维度。'},False,missing
    if plan['kind']=='related':
        return {'kind':'documents','title':'历史归档相关原文（具体问题尚未核验）','body':plan['reason']+'\n\n'+excerpts+'\n'+end,'next':'明确具体询问的范围、标准或办理环节。'},True,missing
    if plan['kind']=='partial':
        return {'kind':'partial','title':'部分历史要求可核实','body':plan['reason']+'\n\n'+excerpts+'\n'+end,'next':'请向官方确认完整办理材料清单及当期有效性。'},False,missing
    kind='compare' if plan['kind']=='compare' else {'scope':'scope','amount':'standard','procedure':'procedure','qualification':'procedure'}.get(plan['dimension'],'documents')
    title='同维度历史归档比较' if kind=='compare' else '已核验历史归档：'+_DIM_LABEL[plan['dimension']]
    view={'kind':kind,'title':title,'body':excerpts+'\n\n'+end,'next':'依据所引完整条款分别核对；实际办理需要当期官方核验。'}
    if kind=='compare':view['comparison']=[{'source_id':s['id'],'text':s['excerpt'],'reference':s['reference'],'page':s['page']} for s in rows]
    return view,True,missing
