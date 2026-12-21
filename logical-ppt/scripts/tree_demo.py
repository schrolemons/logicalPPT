"""Build a small synthetic manuscript and a fully connected example for inspection."""
import argparse
import json
from pathlib import Path
from tree_check import questionnaire, template

WORDS={
 "入口":"请求接收方","执行端":"任务执行方","中转进程":"积攒待转发任务的进程",
 "任务":"一条待执行的记录","任务队列":"执行端读取的队列",
 "任务条件":"任务直接入队","队列写入":"执行端队列的写记录操作",
 "两次写入":"中转进程缓冲一次、队列入队一次","一次写入":"直接写入队列一次",
 "短任务":"试验中给定的短小工作项","50请求每秒":"试验输入速率",
 "写入次数":"每个任务的入队及缓冲写入合计","故障恢复":"故障后的任务重试",
 "写入阶段":"任务进入任务队列前的阶段","读取阶段":"执行端从队列取任务的阶段",
}
ACTIONS={
 "递交":("广泛","将任务从入口传给后续执行环节"),
 "记录":("精确","把一条记录写入给定存储"),
 "读取":("精确","从存储获取已有记录"),
 "写入":("精确","添加一条记录到给定队列"),
 "移交":("广泛","交付任务的处理职责"),
 "测量":("精确","按指定计数口径测定一个量"),
 "跳过":("精确","不执行既定的某次中间写入"),
 "限制":("广泛","收窄方案能有效使用的任务场景"),
 "降低":("广泛","使明确指标下降"),
}
SOURCE_TEXT=(
 "Synthetic tutorial. The gateway puts a job directly into the worker queue.",
 "In the relay baseline a relay writes the job once to staging and once to the worker queue.",
 "At 50 short jobs per second, the baseline writes twice per job and the direct design writes once.",
 "The worker reads the task queue in both cases. Fault recovery is outside this tutorial.",
)
N,V={},{}
LEX={"nouns":{},"verbs":{},"figures":{}}
for i,(word,meaning) in enumerate(WORDS.items(),1):
    N[word]=f"n{i:02}"
    LEX["nouns"][N[word]]={"word":word,"meaning":meaning}
for i,(word,(kind,meaning)) in enumerate(ACTIONS.items(),1):
    V[word]=f"v{i:02}"
    LEX["verbs"][V[word]]={"word":word,"meaning":meaning,"type":kind}

def clause(actor,action,obj,mode="讲道理",end="。"):
    return {"grammar":"动作","mode":mode,"tokens":[{"n":N[actor]},{"v":V[action]},{"n":N[obj]},end]}

def meta(id_,goal,position,opens=None,takes=None):
    return {"id":id_,"goal":goal,"position":position,
            "opens":{k:{"need":q,"nouns":[N[w] for w in terms]} for k,(q,terms) in (opens or {}).items()},
            "takes":takes or [],"evidence":["s1","s2","s3","s4"]}

def edge(a,b,kind,point,answer):
    return {"from":a,"to":b,"type":kind,"point":point,"answer":answer}

def diagram(id_,goal,labels,position=None,opens=None,takes=None):
    return {**meta(id_,goal,position or {},opens,takes),
            "ui":{"kind":"逻辑图","labels":labels},"clauses":[],"diamonds":[]}

def sample(paper):
    result=template()
    result["paper"]={"title":"任务绕过中转进程后，写入怎样减少","file":str(paper),
                     "sources":{f"s{i}":{"locator":f"示例材料第{i}行","quote":l}
                                for i,l in enumerate(SOURCE_TEXT,1)}}
    result["lexicon"]=LEX
    answers={
        "必备概念": ("任务队列保存等候执行端读取的任务，中转进程暂存并转交这些任务。", ["s1", "s2", "s4"]),
        "最小词库": ("入口、中转进程、任务队列和执行端是区分两条路径所需的概念。", ["s1", "s2", "s4"]),
        "图库": ("示例材料没有原图，可用两条入队路径绘制流程图。", ["s1", "s2"]),
        "研究点关键词": ("任务交接、队列写入优化", ["s1", "s2"]),
        "场景的固有特征": ("入口接收任务，执行端从队列读取任务。", ["s1", "s4"]),
        "一句话宏观思路": ("入口把任务直接写进执行端的队列，省去中转写入。", ["s1", "s2"]),
        "说明思路的形象例子": ("同一条任务可以先写中转缓冲区再入队，也可以从入口直接入队。", ["s1", "s2"]),
        "研究动机或启发来源": ("示例给出的设计动机是省去中转写入，材料未交代作者获得灵感的经过。", ["s1", "s2", "s3"]),
        "领域目标": ("任务交接需要把请求送到执行端可以读取的位置。", ["s1", "s4"]),
        "宏观问题或总体挑战": ("这里关心如何在交付任务的同时减少写入开销。", ["s1", "s2", "s3"]),
        "具体研究目标": ("在给定短任务负载下，入口直接入队能否减少每个任务的写入次数？", ["s1", "s2", "s3"]),
        "未解决小问题对实际任务的影响": ("沿用中转路径时，每个短任务都要分别写缓冲区和队列。", ["s2", "s3"]),
        "已有路线": ("示例比较中转入队和直接入队两条路径。", ["s1", "s2"]),
        "选择依据": ("两条路径都把任务交给同一执行端，因此可以对比交接所需的写入次数。", ["s1", "s2", "s4"]),
        "逐路线做法": ("中转路径先把任务暂存再写入队列，直接路径由入口完成入队。", ["s1", "s2"]),
        "逐路线解决的问题": ("两条路线都让执行端能从队列读取任务。", ["s1", "s2", "s4"]),
        "逐路线受限条件": ("在给定的短任务负载下，中转路径每项任务多写一次，直接路径的故障恢复尚未评测。", ["s2", "s3", "s4"]),
        "改进所针对的限制": ("中转路径需要先写缓冲区再写队列。", ["s2"]),
        "具体改变及其作用": ("入口直接入队，省去中转缓冲区的那次写入。", ["s1", "s2", "s3"]),
        "改变对应的技术难点": ("取消中转后仍须把任务交到执行端实际读取的队列。", ["s1", "s4"]),
        "系统输入": ("入口接收一条待执行任务。", ["s1"]),
        "处理步骤": ("入口直接把任务写入队列，执行端从该队列读取。", ["s1", "s4"]),
        "系统输出": ("执行端取得已入队的任务。", ["s1", "s4"]),
        "步骤如何解决前述难点": ("入口写入执行端原有的队列，从而在跳过中转后保留原来的读取路径。", ["s1", "s2", "s4"]),
        "根基创新": ("关键设计是入口可以直接写执行端队列。", ["s1"]),
        "关键性": ("两种方案的读取端相同，写入次数的差异出现在中转缓冲这一步。", ["s1", "s2", "s4"]),
        "实际对比基线": ("实验以经过中转进程的入队路径为基线。", ["s2", "s3"]),
        "与已有路线的差异（如有）": ("基线沿用前述中转路径，材料没有报告额外的实现差异。", ["s2", "s3"]),
        "实验开展方式": ("在相同短任务输入速率下，分别统计中转入队和直接入队每项任务的写入次数。", ["s2", "s3"]),
        "实验任务": ("实验比较短任务入队时每项任务的写入次数。", ["s3"]),
        "实验环境": ("输入速率为每秒50项短任务，材料没有报告硬件配置。", ["s3"]),
        "逐实验所检验主张": ("实验检验直接入队能否省去一次写入。", ["s1", "s2", "s3"]),
        "实验结果": ("中转路径每项任务写两次，直接路径写一次。", ["s3"]),
        "支持的判断": ("直接入队在该负载下每项任务少写一次。", ["s3"]),
        "作者指出的局限": ("示例没有讨论故障恢复。", ["s4"]),
        "横轴设定": ('示例在正文中并列比较中转和直接入队，没有绘制横轴。', ['s3']),
        "纵轴设定": ('示例报告每项任务的写入次数，没有绘制纵轴。', ['s3']),
        "理论解释": ('直接入队把中转缓冲省掉，因此原先写缓冲和写队列两次变成只写队列一次。', ['s1', 's2', 's3']),
        "宏观方法与目标重述": ('作者用直接入队减少任务交接中的写入。', ['s1', 's2']),
        "具体方法简要讲述": ('入口直接写入同一个任务队列，由执行端读取。', ['s1', 's4']),
        "实验结果简要讲述": ('同一短任务负载中，两条路径的计数分别是每项两次和一次。', ['s3']),
        "最终结论": ('直接入队在所测负载中可以通过绕开中转缓冲省去一次写入。', ['s1', 's2', 's3']),
        "具体局限及其后果": ('执行端的读取流程已知，故障时能否可靠交付缺少实验支持。', ['s4']),
        "作者提出的后续方向": ('材料未提出后续研究方向。', ['s4']),
        "优点": ('对照保留了同一读取端，能检验是否省去中转缓冲那次写入。', ['s1', 's2', 's3']),
        "缺点": ('现有比较没有测量重试是否造成重复入队。', ['s3', 's4']),
        "领域前景与本文价值": ('减少任务路径上的存储操作有实用价值，该示例明确展示了一次可省去的写入。', ['s1', 's2', 's3']),
    }
    def obj(name,ref,links=None,**extra):
        return {"name":name,"evidence":[ref],"links":links or {},**extra}
    inventory={
        "concepts":{"queue":obj("任务队列","s4")},
        "goals":{"writes":obj("减少每项短任务的写入次数","s3")},
        "routes":{"relay":obj("中转入队","s2"),"direct":obj("直接入队","s1")},
        "limits":{"extra":obj("中转缓冲产生额外写入","s2",{"routes":["relay"]},selected=True),
                  "recovery":obj("故障恢复不在比较范围内","s4",{"routes":["relay","direct"]},selected=False)},
        "changes":{"bypass":obj("绕过中转缓冲","s1",{"limits":["extra"]})},
        "challenges":{"delivery":obj("取消中转后仍把任务交给原读取端","s4",{"changes":["bypass"]})},
        "steps":{"enqueue":obj("任务入队","s1",{"challenges":["delivery"]}),
                 "read":obj("执行端取任务","s4",{"challenges":["delivery"]})},
        "components":{"gateway":obj("直接入队的入口","s1",{"steps":["enqueue"],"challenges":["delivery"]})},
        "baselines":{"staged":obj("中转入队基线","s2",{"routes":["relay"]})},
        "experiments":{"count":obj("短任务写入计数","s3",{"goals":["writes"],"baselines":["staged"]})},
        "paperLimits":{"fault":obj("未覆盖故障恢复","s4")},
    }
    result["answerObjects"]={k:{"items":v,"coverageEvidence":["s1","s2","s3","s4"]} for k,v in inventory.items()}
    specific={
        "已有路线": {"relay":"中转入队先写暂存区，再写入队列。","direct":"直接入队由入口写入执行端队列。"},
        "选择依据": {"relay":"中转路径给出了保留缓冲写入时的比较基准。","direct":"直接路径保留相同读取端，可测量跳过中转后的写入次数。"},
        "逐路线做法":{"relay":"中转进程先暂存任务再写入队列。","direct":"入口直接将任务写入队列。"},
        "逐路线解决的问题":{"relay":"中转进程把任务交给执行端读取的队列。","direct":"直接入队仍能把任务交给同一读取端。"},
        "逐路线受限条件":{"relay":"每项短任务需要多一次暂存写入。","direct":"该比较没有测量故障恢复开销。"},
        "具体限制":{"extra":"每项任务多一次缓冲写入。","recovery":"示例没有检验故障恢复。"},
        "步骤输入":{"enqueue":"入口接收一个任务。","read":"队列中已有待执行任务。"},
        "处理步骤":{"enqueue":"入口写入执行端的队列。","read":"执行端读取队列中的任务。"},
        "步骤输出":{"enqueue":"任务已经写入队列。","read":"执行端取得任务。"},
    }
    _,questions=questionnaire()
    for q in questions:
        for part,group in q["fields"].items():
            cell=result["answers"][q["id"]]
            if not group:
                sentence,refs=answers[part]
                cell[part]={"clauses":[{"text":sentence}],"evidence":refs}
                continue
            for member,entry in inventory[group].items():
                if part in specific:
                    sentence,refs=specific[part][member],list(dict.fromkeys(entry["evidence"]+["s1","s2","s3","s4"]))
                else:
                    sentence,refs=answers[part]
                cell[part]["rows"][member]={"clauses":[{"text":sentence}],"evidence":refs}
    graph_id="whole"
    root={**meta("p1","比较两种写入路径，说明任务入队后还需读取。",{graph_id:"总"},
                 {"write":("任务怎样进入队列？",["任务"]),
                  "read":("谁读取入队的任务？",["任务"])}),
          "title":"任务交接总览","headings":["每秒输入50项短任务时两条路径的写入次数"],
          "speech":"先比较两种路径的写入次数，再看执行端怎样读取任务。",
          "components":[
            diagram("relay","交代中转路径每项任务写入两次。",["中转进程先写缓冲区，再写入队列","写入次数","每项任务写入两次"],
                    {"compare":"方向"},{"write":("多出来的是哪次任务写入？",["任务"])}),
            diagram("direct","交代直接入队时每项任务只写入一次。",["直接写入队列","写入次数","每项任务写入一次"],
                    {"compare":"方向"},{"keep":("直接方案保留哪次任务写入？",["任务"])}),
            diagram("finding","解释直接路径省去了哪次写入。",["写入次数","入口直接把任务入队，省去中转进程的缓冲写入。","入队后的任务等待读取"],
                    {"compare":"归结"},takes=["relay.write","direct.keep"])],
          "diamonds":[{"id":"compare","pattern":"对比归结","axis":"写入次数",
                       "members":["relay","direct","finding"],"edges":[
                        edge("relay","finding","回应","write","省去中转进程的缓冲写入"),
                        edge("direct","finding","回应","keep","入口直接把任务入队")]}]}
    paragraph=[
        {**meta("s1","指出由入口递交任务。",{"explain":"总起"},{"where":("具体写到哪里？",["任务"])}),
         **clause("入口","递交","任务")},
        {**meta("s2","举例说明任务写入动作。",{"explain":"例证"},
                 {"why":("这样每项任务要写入几次？",["任务"])},["s1.where"]),
         "mode":"举例","text":"入口把任务直接写入执行端的任务队列。"},
        {**meta("s3","说明省去中转的直接结果。",{"explain":"归纳"},takes=["s2.why"]),
         "mode":"讲道理","text":"每秒输入50项短任务时，省去中转进程的缓冲写入使每项任务的写入次数从两次减到一次。"},
    ]
    p2={**meta("p2","展开任务写入阶段。",{graph_id:{"role":"分","label":"写入阶段"}},takes=["p1.write"]),
        "title":"写入阶段","headings":["任务直接入队"],"speech":"入口直接把任务写入执行端的队列。",
        "components":[{**meta("c1","说明直接入队如何减少每项任务的写入次数。",{}),"ui":{"kind":"正文","labels":["入口将任务写到执行端的队列"]},
                       "clauses":paragraph,"diamonds":[{"id":"explain","pattern":"总起例证归纳",
                        "members":["s1","s2","s3"],"edges":[edge("s1","s2","例证","where","写入执行端的任务队列"),
                                                           edge("s2","s3","归纳","why","写入次数从两次减到一次")]}]}],"diamonds":[]}
    p3={**meta("p3","说明两条路径下执行端都从同一队列读取任务。",{graph_id:{"role":"分","label":"读取阶段"}},takes=["p1.read"]),
        "title":"读取阶段","headings":["执行端读取任务队列"],"speech":"执行端仍然从同一个任务队列读取任务。",
        "components":[diagram("c1","说明执行端从任务队列读取任务。",["两种路径下执行端都从同一个任务队列读取任务"])],"diamonds":[]}
    result["deck"]={"pages":[root,p2,p3],"diamonds":[{"id":graph_id,"pattern":"总分","members":["p1","p2","p3"],
             "edges":[edge("p1","p2","展开","write","任务直接入队"),edge("p1","p3","展开","read","执行端读取任务队列")]}]}
    result["requireInputs"]=True
    result["deck"]["contextInput"]={"question":"从写入到读取，直接入队改变了任务交接的哪个环节，保留了哪个环节？","entries":{
        "p1":{"answer":"省去中转进程的缓冲写入","reason":"总览说明写入路径的变化，并引出读取环节。"}}}
    root["contextInput"]={"question":"两条入队路径各写几次？","entries":{
        "relay":{"answer":"每项任务写入两次","reason":"给出中转路径的基准。"},
        "direct":{"answer":"每项任务写入一次","reason":"给出直接入队的计数。"}}}
    p2["contextInput"]={"question":"入口怎样把任务交给执行端？","entries":{
        "c1":{"answer":"入口将任务写到执行端的队列","reason":"指出写入方和目的地。"}}}
    p2["components"][0]["contextInput"]={"question":"谁负责递交任务？","entries":{
        "s1":{"answer":"入口递交任务","reason":"指出递交任务的主体。"}}}
    p3["contextInput"]={"question":"执行端从哪里读取任务？","entries":{
        "c1":{"answer":"执行端都从同一个任务队列读取任务","reason":"指出读取方及其读取的队列。"}}}
    return result

def pdf_bytes():
    stream=("BT /F1 9 Tf 40 750 Td 18 TL "+" T* ".join(f"({line}) Tj" for line in SOURCE_TEXT)+" ET").encode("ascii")
    bodies=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
      b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
      f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream",
      b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    data=bytearray(b"%PDF-1.4\n");offsets=[]
    for n,body in enumerate(bodies,1):
        offsets.append(len(data));data.extend(f"{n} 0 obj\n".encode()+body+b"\nendobj\n")
    xref=len(data)
    data.extend(("xref\n0 6\n0000000000 65535 f \n"+"".join(f"{o:010d} 00000 n \n" for o in offsets)
                 +f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").encode())
    return data

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("folder",type=Path);folder=p.parse_args().folder
    folder.mkdir(parents=True,exist_ok=True)
    paper=folder/"sample.pdf";draft=folder/"sample.json"
    if paper.exists() or draft.exists():p.error("示例目录已有同名文件。")
    paper.write_bytes(pdf_bytes())
    draft.write_text(json.dumps(sample(paper.name),ensure_ascii=False,indent=2),encoding="utf8")
    print(draft.resolve())
