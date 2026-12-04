"""Build a small synthetic manuscript and a fully connected example for inspection."""
import argparse
import json
from pathlib import Path
from tree_check import QUESTIONNAIRE, questionnaire, template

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

def diagram(id_,labels,position=None,opens=None,takes=None):
    return {**meta(id_,"以同一写入次数比较两条任务路径。",position or {},opens,takes),
            "ui":{"kind":"逻辑图","labels":labels},"clauses":[],"diamonds":[]}

def sample(paper):
    result=template()
    result["paper"]={"title":"任务绕过中转进程后，写入怎样减少","file":str(paper),
                     "sources":{f"s{i}":{"locator":f"示例材料第{i}行","quote":l}
                                for i,l in enumerate(SOURCE_TEXT,1)}}
    result["lexicon"]=LEX
    answers=(
      [("入口","递交","任务")],
      [("执行端","读取","任务队列"),("入口","记录","任务")],
      [("入口","递交","任务"),("中转进程","记录","短任务"),("中转进程","记录","两次写入")],
      [("入口","记录","任务队列")],
      [("入口","递交","任务")],
      [("入口","降低","写入次数")],
      [("中转进程","记录","两次写入")],
      [("中转进程","记录","任务"),("入口","降低","写入次数")],
      [("中转进程","移交","任务"),("入口","递交","任务"),("中转进程","记录","两次写入")],
      [("中转进程","记录","两次写入"),("入口","记录","一次写入")],
      [("入口","跳过","中转进程"),("入口","读取","任务"),("入口","记录","任务队列"),("执行端","读取","任务队列")],
      [("故障恢复","限制","写入阶段")],
      [("入口","记录","任务队列")],
      [("入口","跳过","中转进程"),("入口","降低","写入次数")],
      [("中转进程","递交","任务"),("中转进程","记录","两次写入")],
      [("入口","记录","短任务"),("入口","记录","50请求每秒")],
      [("入口","降低","写入次数"),("中转进程","记录","两次写入"),("入口","测量","写入次数"),("入口","记录","短任务")],
      [("入口","记录","一次写入"),("中转进程","记录","两次写入"),("入口","降低","写入次数"),("入口","记录","50请求每秒")],
      [("入口","降低","写入次数"),("入口","跳过","中转进程"),("入口","记录","一次写入")],
      [("故障恢复","限制","读取阶段"),("执行端","读取","任务队列")],
      [("故障恢复","限制","写入阶段")],
    )
    _,questions=questionnaire()
    for q,decoded in zip(questions,answers,strict=True):
        for part,atoms in zip(q["parts"],decoded,strict=True):
            result["answers"][q["id"]][part]={"clauses":[clause(*atoms)],
                                               "evidence":["s1","s2","s3","s4"]}
    graph_id="whole"
    root={**meta("p1","交代任务绕过中转后，为什么减少写入。",{graph_id:"总"},
                 {"write":("任务怎样进入队列？",["任务"]),
                  "read":("入队的任务由谁取走？",["任务"])}),
          "title":"任务交接总览","headings":["两条路径的写入次数"],
          "speech":"先比较直接写入与经中转，再说明执行端如何读取。",
          "components":[
            diagram("relay",["经中转进程","写入次数","每项任务写入两次"],
                    {"compare":"方向"},{"write":("多出来的是哪次任务写入？",["任务"])}),
            diagram("direct",["直接写入队列","写入次数","每项任务写入一次"],
                    {"compare":"方向"},{"keep":("直接方案保留哪次任务写入？",["任务"])}),
            diagram("finding",["写入次数","入口直接把任务入队，省去中转进程的缓冲写入。"],
                    {"compare":"归结"},takes=["relay.write","direct.keep"])],
          "diamonds":[{"id":"compare","pattern":"对比归结","axis":"写入次数",
                       "members":["relay","direct","finding"],"edges":[
                        edge("relay","finding","回应","write","省去中转进程的缓冲写入"),
                        edge("direct","finding","回应","keep","入口直接把任务入队")]}]}
    paragraph=[
        {**meta("s1","提出直接入队。",{"explain":"总起"},{"where":("具体写到哪里？",["任务"])}),
         **clause("入口","递交","任务")},
        {**meta("s2","举例说明任务写入动作。",{"explain":"例证"},
                 {"why":("因此改变了哪个写入量？",["任务"])},["s1.where"]),
         **clause("入口","记录","任务",mode="举例")},
        {**meta("s3","说明省去中转的直接结果。",{"explain":"归纳"},takes=["s2.why"]),
         "grammar":"条件","mode":"讲道理", "tokens":[{"n":N["入口"]},"直接",{"v":V["写入"]},{"n":N["任务队列"]},"时，",
                           {"n":N["任务"]},{"v":V["降低"]},{"n":N["写入次数"]},"。"]},
    ]
    p2={**meta("p2","展开任务写入阶段。",{graph_id:{"role":"分","label":"写入阶段"}},takes=["p1.write"]),
        "title":"写入阶段","headings":["任务直接入队"],"speech":"入口直接把任务写入执行端的队列。",
        "components":[{**meta("c1","从原则、例证到结论。",{}),"ui":{"kind":"正文","labels":["入口将任务写到执行端的队列"]},
                       "clauses":paragraph,"diamonds":[{"id":"explain","pattern":"总起例证归纳",
                        "members":["s1","s2","s3"],"edges":[edge("s1","s2","例证","where","入口记录任务"),
                                                           edge("s2","s3","归纳","why","降低写入次数")]}]}],"diamonds":[]}
    p3={**meta("p3","展开执行端如何取任务。",{graph_id:{"role":"分","label":"读取阶段"}},takes=["p1.read"]),
        "title":"读取阶段","headings":["执行端读取任务队列"],"speech":"执行端仍然从同一个任务队列取记录。",
        "components":[diagram("c1",["执行端从任务队列取出记录"])],"diamonds":[]}
    result["deck"]={"pages":[root,p2,p3],"diamonds":[{"id":graph_id,"pattern":"总分","members":["p1","p2","p3"],
             "edges":[edge("p1","p2","展开","write","任务直接入队"),edge("p1","p3","展开","read","执行端读取任务队列")]}]}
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
