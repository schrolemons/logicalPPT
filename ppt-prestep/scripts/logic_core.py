"""Typed, pure S-expression rule language. The evaluator interprets only the forms below."""
from collections import defaultdict
from dataclasses import dataclass
from difflib import get_close_matches
import json
import re
import unicodedata

TYPES = ("bool", "int", "str")
RELATIONS = {"frame":1, "node":2, "edge":3, "next":2, "shown":2, "role":2,
             "section":2, "subtitle":2, "member":2}
OPS = {"inc":(("int",),"int"), "dec":(("int",),"int"), "zero":(("int",),"bool"),
       "eq":(("T","T"),"bool"), "not":(("bool",),"bool"), "and":(("bool","bool"),"bool"),
       "or":(("bool","bool"),"bool")}
FORMS = {"func":"(func name ((parameter type) ...) result-type body)",
         "assert":'(assert boolean-expression) or (assert "label" boolean-expression)', "if":"(if condition then-expression else-expression)"}
RESERVED = set(FORMS) | set(OPS) | set(RELATIONS) | set(TYPES) | {"true","false"}
LIMITS = dict(source=240000, tokens=48000, depth=60, functions=128, assertions=1024, parameters=24,
              integer_digits=80, string=4096, identifier=96, fuel_max=50000, facts=20000,
              facts_chars=1000000, diagnostics=1200)
MAX_INT = 10 ** LIMITS["integer_digits"] - 1
INTEGER = re.compile(r"[+-]?[0-9]+\Z")


def catalog():
    signatures = {k:{"args":list(args),"returns":out} for k,(args,out) in OPS.items()}
    relations = {k:{"args":["str"]*n,"returns":"bool"} for k,n in RELATIONS.items()}
    return dict(forms=dict(FORMS), types=list(TYPES), operations=signatures, relations=relations,
                literals=["true","false"])


@dataclass(frozen=True)
class Node:
    kind: str
    value: object
    line: int
    column: int
    end_line: int
    end_column: int


def pos(node):
    return dict(line=node.line if node else None, column=node.column if node else None,
                end_line=node.end_line if node else None, end_column=node.end_column if node else None)


def diagnostic(code, message, hint, where=None, **extra):
    loc = pos(where)
    return dict(code=code, severity=extra.pop("severity","error"), message=message, hint=hint, **loc,
                end={"line":loc["end_line"],"column":loc["end_column"]}, **extra)


def point(line, col):
    return Node("point",None,line,col,line,col)


def symbol(node):
    return node.value if node.kind == "symbol" else None


def identifier(name):
    return (isinstance(name,str) and len(name) <= LIMITS["identifier"] and
            not name.startswith("-") and not name.endswith("-") and name.replace("-","_").isidentifier())


def normalized(text):
    return "".join(unicodedata.normalize("NFKC",text).split()).casefold()


class Problems(list):
    def add(self, code, message, hint, where=None, **extra):
        if len(self) < LIMITS["diagnostics"]:
            self.append(diagnostic(code,message,hint,where,**extra))
        elif len(self) == LIMITS["diagnostics"]:
            self.append(diagnostic("CORE_LIMIT_DIAGNOSTICS","诊断数量达到上限。","先修复已列出的诊断再重试。",where))


def parse(source, errors):
    if not isinstance(source,str) or len(source) > LIMITS["source"]:
        errors.add("CORE_LIMIT_SOURCE","源程序类型或长度超出范围。","传入限额内的字符串。")
        return []
    source=source.replace("\r\n","\n").replace("\r","\n")
    roots, stack = [], []
    i, line, col, count = 0, 1, 1, 0
    while i < len(source):
        ch = source[i]
        if ch.isspace():
            i += 1
            if ch == "\n":
                line += 1
                col = 1
            else:
                col += 1
            continue
        if ch == ";":
            end = source.find("\n",i)
            end = len(source) if end < 0 else end
            col += end-i
            i = end
            continue
        count += 1
        if count > LIMITS["tokens"]:
            errors.add("CORE_LIMIT_TOKENS","词元数量超过上限。","将规则拆为更小的检查文件。",point(line,col))
            break
        start, startcol = i, col
        if ch == "(":
            if len(stack) >= LIMITS["depth"]:
                errors.add("CORE_LIMIT_DEPTH","表达式嵌套太深。","提取命名函数以减小语法嵌套。",point(line,col))
                return roots
            stack.append((line,col,[]))
            i += 1
            col += 1
            continue
        if ch == ")":
            i += 1
            col += 1
            if not stack:
                errors.add("CORE_SYNTAX_CLOSE","多余的右括号。","删除此右括号或补相应左括号。",
                           Node("token",ch,line,startcol,line,col))
                continue
            sl, sc, children = stack.pop()
            node = Node("list",children,sl,sc,line,col)
        elif ch == '"':
            i += 1
            while i < len(source) and source[i] not in '\r\n"':
                if source[i] == "\\" and i+1 < len(source) and source[i+1] not in "\r\n":
                    i += 2
                else:
                    i += 1
            closed = i < len(source) and source[i] == '"'
            if closed:
                i += 1
            raw = source[start:i]
            col += len(raw)
            where = Node("bad",None,line,startcol,line,col)
            try:
                if not closed:
                    raise ValueError("字符串缺少结束引号")
                value = json.loads(raw)
                if len(value) > LIMITS["string"]:
                    errors.add("CORE_LIMIT_STRING","文本字面量过长。","使用简短的屏显引文或标识。",where)
                    value = ""
                node = Node("str",value,line,startcol,line,col)
            except ValueError as exc:
                errors.add("CORE_SYNTAX_STRING",str(exc),"使用成对双引号及合法的JSON转义。",where)
                node = where
        else:
            while i < len(source) and not source[i].isspace() and source[i] not in '();"':
                i += 1
            raw = source[start:i]
            col += len(raw)
            where = Node("bad",None,line,startcol,line,col)
            if INTEGER.fullmatch(raw):
                if len(raw.lstrip("+-")) > LIMITS["integer_digits"]:
                    errors.add("CORE_LIMIT_INTEGER","整数字面量超过位数上限。","缩小验证示例的整数。",where)
                    node = where
                else:
                    node = Node("int",int(raw),line,startcol,line,col)
            elif raw in ("true","false"):
                node = Node("bool",raw=="true",line,startcol,line,col)
            elif identifier(raw):
                node = Node("symbol",raw,line,startcol,line,col)
            else:
                errors.add("CORE_SYNTAX_TOKEN","无法识别此词元。","标识符用汉字、字母、数字、下划线或内部连字符，文本加双引号。",where)
                node = where
        (stack[-1][2] if stack else roots).append(node)
    for sl, sc, children in stack:
        errors.add("CORE_SYNTAX_OPEN","左括号没有闭合。","在对应表达式末尾补右括号。",Node("token","(",sl,sc,sl,sc+1))
    return roots


def undefined(name, names, at, errors):
    choices = get_close_matches(name, sorted(names), n=2, cutoff=0.72)
    hint = f"检查是否想写{choices[0]}。" if choices else "先定义函数；变量仅在其函数参数作用域内有效。"
    fix = {"replacement":choices[0]} if len(choices)==1 else {}
    errors.add("CORE_SYMBOL_UNDEFINED",f"未定义的名字{name}。",hint,at,actual=name,**fix)


def arity(name, got, want, at, errors):
    errors.add("CORE_ARITY",f"{name}需要{want}个参数，实际收到{got}个。","按签名补齐或删除参数。",at,
               expected=want,actual=got)


def expect(got, want, at, errors):
    if got is not None and got != want:
        errors.add("CORE_TYPE",f"此处需要{want}，实际为{got}。","检查参数顺序、文字引号和函数返回类型。",at,
                   expected=want,actual=got)


@dataclass
class Function:
    name: str
    params: list
    returns: str
    body: Node


def infer(node, scope, functions, errors):
    if node.kind in TYPES:
        return node.kind
    if node.kind == "bad":
        return None
    if node.kind == "symbol":
        if node.value not in scope:
            undefined(node.value,scope,node,errors)
        return scope.get(node.value)
    terms = node.value
    if not terms or not symbol(terms[0]):
        errors.add("CORE_SYNTAX_CALL","调用的第一项应为名字。","写成(函数名 参数...)。",node)
        return None
    head, args = terms[0], terms[1:]
    name = head.value
    types = [infer(a,scope,functions,errors) for a in args]
    if name == "if":
        if len(args) != 3:
            arity(name,len(args),3,head,errors)
            return None
        expect(types[0],"bool",args[0],errors)
        if types[1] is not None:
            expect(types[2],types[1],args[2],errors)
        return types[1] or types[2]
    if name in functions:
        fn = functions[name]
        wants, returns = [t for _,t in fn.params], fn.returns
    elif name in OPS:
        wants, returns = OPS[name]
    elif name in RELATIONS:
        wants, returns = ["str"]*RELATIONS[name], "bool"
    else:
        undefined(name,set(functions)|set(OPS)|set(RELATIONS)|{"if"},head,errors)
        return None
    if len(wants) != len(args):
        arity(name,len(args),len(wants),head,errors)
    for i,(got,want) in enumerate(zip(types,wants)):
        if want == "T":
            if i and types[0] is not None:
                expect(got,types[0],args[i],errors)
        else:
            expect(got,want,args[i],errors)
    return returns


def name_ok(node, errors):
    name = symbol(node)
    if not name or name in RESERVED:
        errors.add("CORE_SYMBOL_NAME","声明处需要一个可用的新名字。","选用核心词以外的标识符。",node)
        return False
    return True


def signature(parts, functions, errors):
    _, name, params, ret, body = parts
    if not name_ok(name,errors):
        return None
    if name.value in functions:
        errors.add("CORE_SYMBOL_DUPLICATE",f"函数{name.value}重复定义。","给两个定义不同的名字。",name)
        return None
    if params.kind != "list":
        errors.add("CORE_SYNTAX_PARAMS","参数表应使用括号。","例如((n int) (page str))。",params)
        return None
    if len(params.value) > LIMITS["parameters"]:
        errors.add("CORE_LIMIT_PARAMS","函数参数超过上限。","将规则拆成更小的函数。",params)
        return None
    specs, locations, used = [], [], set()
    start = len(errors)
    if symbol(ret) not in TYPES:
        errors.add("CORE_TYPE_NAME","未知返回类型。","使用bool、int或str。",ret,expected=list(TYPES))
    for p in params.value:
        if p.kind != "list" or len(p.value) != 2:
            errors.add("CORE_SYNTAX_PARAM","参数应为(名字 类型)。","例如(n int)。",p)
            continue
        var, ty = p.value
        if not name_ok(var,errors):
            continue
        if var.value in used:
            errors.add("CORE_SYMBOL_DUPLICATE",f"参数{var.value}重复。","为各参数使用不同的名字。",var)
        used.add(var.value)
        if symbol(ty) not in TYPES:
            errors.add("CORE_TYPE_NAME","未知参数类型。","使用bool、int或str。",ty,expected=list(TYPES))
        specs.append((var.value,symbol(ty)))
        locations.append(dict(name=var.value,type=symbol(ty),**pos(var)))
    if len(errors) != start:
        return None
    return Function(name.value,specs,ret.value,body), dict(kind="func",name=name.value,params=locations,returns=ret.value,**pos(name))


def compile_source(source):
    errors = Problems()
    roots = parse(source,errors)
    parse_errors=list(errors)
    functions, definitions, statements, assertions, labels = {}, [], [], [], set()
    counts = {"func":0,"assert":0}
    for root in roots:
        parts = root.value if root.kind=="list" else []
        head = symbol(parts[0]) if parts else None
        label = parts[1].value if len(parts)>1 and parts[1].kind in ("symbol","str") else ""
        row = {"kind":head if head in counts else "unknown","name":label,"status":"invalid","detail":"",
               **pos(root)}
        statements.append(row)
        damaged = next((e for e in parse_errors if e["line"] is not None and
                        (root.line,root.column) <= (e["line"],e["column"]) < (root.end_line,root.end_column)),None)
        start = len(errors)
        if head not in counts:
            errors.add("CORE_SYNTAX_TOP","顶层只接受func或assert。","在函数体内使用普通表达式。",parts[0] if parts else root)
        else:
            counts[head] += 1
            max_count = LIMITS["functions" if head=="func" else "assertions"]
            if counts[head] > max_count:
                errors.add("CORE_LIMIT_STATEMENTS","此类声明数量超过上限。","拆分检查文件。",parts[0])
            elif head=="func" and len(parts)!=5:
                arity(head,len(parts)-1,4,parts[0],errors)
            elif head=="assert" and len(parts) not in (2,3):
                errors.add("CORE_ARITY","assert需要条件，前面可加一个文字标签。","写(assert 条件)或(assert \"标签\" 条件)。",
                           parts[0],expected=[1,2],actual=len(parts)-1)
            elif head=="func":
                decl = signature(parts,functions,errors)
                if decl:
                    fn, info = decl
                    # The provisional signature permits self-recursion but never a later declaration.
                    scope = dict(fn.params)
                    functions[fn.name] = fn
                    expect(infer(fn.body,scope,functions,errors),fn.returns,fn.body,errors)
                    if len(errors)>start or damaged:
                        del functions[fn.name]
                    else:
                        definitions.append(info)
            else:
                lab = parts[1]
                if len(parts)==2:
                    row["name"]=f"第{root.line}行第{root.column}列"
                elif lab.kind != "str" or not lab.value.strip():
                    errors.add("CORE_SYNTAX_LABEL","断言需要非空的双引号标签。","使用读者能认出的检查名称。",lab)
                elif lab.value in labels:
                    errors.add("CORE_SYMBOL_DUPLICATE","断言标签重复。","按检查目的使用不同标签。",lab)
                else:
                    labels.add(lab.value)
                expression=parts[-1]
                expect(infer(expression,{},functions,errors),"bool",expression,errors)
                if len(errors)==start and not damaged:
                    assertions.append((row,expression))
        if damaged:
            row["detail"]=damaged["message"]
        elif len(errors)==start:
            row.update(status="defined" if head=="func" else "checked",detail="类型检查通过")
        else:
            row["detail"]=errors[start]["message"]
    return functions, definitions, statements, assertions, errors


def result(status, symbols, statements, diagnostics, **extra):
    return dict(status=status,passed=status=="passed",symbols=symbols,statements=statements,
                diagnostics=list(diagnostics),errors=list(diagnostics),limits=dict(LIMITS),**extra)


def analyze(source):
    """Pure IDE preflight. A function-only edit buffer is valid; no assertion executes."""
    _, syms, rows, _, errors = compile_source(source)
    return result("invalid" if errors else "passed",syms,rows,errors)



class Deferred(Exception):
    def __init__(self, code, message, hint, where):
        self.code, self.message, self.hint, self.where = code, message, hint, where
        super().__init__(message)


class Budget:
    def __init__(self, starting):
        self.starting, self.remaining = starting, starting

    def spend(self, at, cost=1):
        self.remaining -= cost
        if self.remaining < 0:
            self.remaining = 0
            raise Deferred("CORE_FUEL","本条断言的执行预算耗尽。","检查递归是否有基例或缩小输入。",at)


class FactDB:
    def __init__(self, facts, errors):
        self.tables, self.screens, self.partial, self.quote_keys = {}, defaultdict(list), set(), {}
        if not isinstance(facts,dict):
            errors.add("CORE_FACT_TYPE","事实集合应为对象。","用谓词名映射到字符串元组列表。",path="facts")
            return
        if len(facts)>len(RELATIONS)+1:
            errors.add("CORE_LIMIT_FACTS","关系表数量超过词表大小。","只传入列出的事实关系及可选partial。",path="facts")
            return
        total_chars, total_rows = 0, 0
        for name, records in facts.items():
            path = f"facts.{name}"
            if name == "partial":
                if (not isinstance(records,(list,tuple)) or len(records)>len(RELATIONS) or
                        any(not isinstance(x,str) or x not in RELATIONS for x in records)):
                    errors.add("CORE_FACT_PARTIAL","partial含无效的关系名。","列出只有部分正向记录的关系。",path=path)
                else:
                    self.partial.update(records)
                continue
            if name not in RELATIONS:
                errors.add("CORE_FACT_NAME",f"未知事实关系{name}。","使用已注册的谓词名。",path=path)
                continue
            if not isinstance(records,(list,tuple)):
                errors.add("CORE_FACT_TYPE","事实表应为列表。","每行使用该谓词签名对应的字符串元组。",path=path)
                continue
            total_rows += len(records)
            if total_rows > LIMITS["facts"]:
                errors.add("CORE_LIMIT_FACTS","事实条数超过上限。","缩小运行所用的事实集合。",path=path)
                return
            table = self.tables[name] = set()
            for i,row in enumerate(records):
                row_path = f"{path}[{i}]"
                if not isinstance(row,(list,tuple)) or len(row) != RELATIONS[name]:
                    errors.add("CORE_FACT_ARITY","事实记录的列数与谓词签名不符。","按谓词签名提供记录。",path=row_path,
                               expected=RELATIONS[name],actual=len(row) if isinstance(row,(tuple,list)) else type(row).__name__)
                    continue
                for j,cell in enumerate(row):
                    if not isinstance(cell,str) or (not cell.strip() and not (name=="shown" and j==1)):
                        errors.add("CORE_FACT_TYPE","事实单元格需要文本。","页面及节点标识应为非空字符串。",path=f"{row_path}[{j}]")
                        break
                    total_chars += len(cell)
                    if total_chars > LIMITS["facts_chars"]:
                        errors.add("CORE_LIMIT_FACTS","事实文本总长度超限。","裁剪到本次需要审理的材料。",path=row_path)
                        return
                else:
                    key = tuple(row)
                    if key not in table and name=="shown":
                        self.screens[key[0]].append(normalized(key[1]))
                    table.add(key)

    def query(self, name, args, where, budget):
        if name in self.tables:
            if name=="shown":
                page, quote = args
                if quote not in self.quote_keys:
                    self.quote_keys[quote] = normalized(quote)
                wanted = self.quote_keys[quote]
                if not wanted:
                    return False
                if page in self.screens:
                    for line in self.screens[page]:
                        budget.spend(where,1+len(line)//256)
                        if wanted in line:
                            return True
                    if name not in self.partial:
                        return False
            else:
                if tuple(args) in self.tables[name]:
                    return True
                if name not in self.partial:
                    return False
        raise Deferred("CORE_UNKNOWN",f"缺少足以判断{name}{tuple(args)}的完整事实。",
                       "补充相应事实表或本页实投影材料后重放。",where)


def calculate(name, args, where):
    if name == "eq":
        return args[0]==args[1]
    if name == "not":
        return not args[0]
    if name == "zero":
        return args[0]==0
    value = args[0] + (1 if name=="inc" else -1)
    if abs(value)>MAX_INT:
        raise Deferred("CORE_LIMIT_INTEGER","计算中产生的整数超出位数预算。","缩小输入或改用更短的验证问题。",where)
    return value


def evaluate(expr, functions, db, budget):
    # The explicit continuation stack does not use Python recursion for a rule call.
    work, values = [("expr",expr,{})], []
    while work:
        item = work.pop()
        tag = item[0]
        if tag == "expr":
            _, node, env = item
            budget.spend(node)
            if node.kind in TYPES:
                values.append(node.value)
                continue
            if node.kind == "symbol":
                values.append(env[node.value])
                continue
            head, *args = node.value
            name = head.value
            if name == "if":
                work.append(("branch",args[1],args[2],env))
                work.append(("expr",args[0],env))
            elif name in ("and","or"):
                work.append(("short",name,args[1],env))
                work.append(("expr",args[0],env))
            else:
                work.append(("apply",head,len(args)))
                for arg in reversed(args):
                    work.append(("expr",arg,env))
        elif tag == "branch":
            _, yes, no, env = item
            work.append(("expr",yes if values.pop() else no,env))
        elif tag == "short":
            _, name, right, env = item
            left = values.pop()
            if (name=="and" and not left) or (name=="or" and left):
                values.append(left)
            else:
                work.append(("expr",right,env))
        else:
            _, head, n = item
            args = values[-n:] if n else []
            if n:
                del values[-n:]
            name = head.value
            if name in functions:
                fn = functions[name]
                work.append(("expr",fn.body,{key:val for (key,_),val in zip(fn.params,args)}))
            elif name in RELATIONS:
                values.append(db.query(name,args,head,budget))
            else:
                values.append(calculate(name,args,head))
    return values[0]


def run(source, facts, *, fuel=10000):
    """Compile then independently execute every assertion in a well-formed program."""
    functions, syms, rows, assertions, errors = compile_source(source)
    if type(fuel) is not int or not 1<=fuel<=LIMITS["fuel_max"]:
        errors.add("CORE_LIMIT_FUEL","fuel超出允许的整数范围。","输入1至fuel_max之间的整数。",path="fuel",
                   expected=[1,LIMITS["fuel_max"]],actual=fuel if type(fuel) in (int,bool) else type(fuel).__name__)
    db = FactDB(facts,errors)
    if errors:
        for row,_ in assertions:
            row.update(status="not_run",detail="输入或静态检查有错误，本次未执行。")
        return result("invalid",syms,rows,errors)
    status = "passed"
    if not assertions:
        errors.add("CORE_NO_ASSERT","没有可执行的断言。","至少添加一个(assert 布尔式)。",severity="warning")
        status = "inconclusive"
    for row, expr in assertions:
        budget = Budget(fuel)
        try:
            value = evaluate(expr,functions,db,budget)
            row.update(status="passed" if value else "failed",detail="断言成立" if value else "断言为假")
            if not value:
                errors.add("CORE_ASSERT_FALSE",f"断言“{row['name']}”为假。","核对规则所引用的事实、节点及顺序。",expr,
                           expected=True,actual=False,statement_line=row["line"],statement_column=row["column"])
                status = "failed"
        except Deferred as exc:
            errors.add(exc.code,exc.message,exc.hint,exc.where,severity="warning",
                       statement_line=row["line"],statement_column=row["column"])
            row.update(status="inconclusive",detail=exc.message)
            if status != "failed":
                status = "inconclusive"
        row["steps"] = fuel-budget.remaining
    return result(status,syms,rows,errors,fuel_per_assert=fuel)



def main():
    import argparse
    from pathlib import Path

    ap = argparse.ArgumentParser(description="运行或静态检查独立的规则源文件。")
    ap.add_argument("source",type=Path)
    ap.add_argument("--facts",type=Path)
    ap.add_argument("--fuel",type=int,default=10000)
    ap.add_argument("--lint",action="store_true")
    ap.add_argument("--json",action="store_true")
    args=ap.parse_args()

    def load_text(path, maximum):
        with path.open("rb") as f:
            data=f.read(maximum+1)
        if len(data)>maximum:
            raise ValueError("输入文件超过长度预算")
        return data.decode("utf-8-sig")

    path=args.source
    try:
        source=load_text(path,4*LIMITS["source"]+4)
        if args.lint:
            report=analyze(source)
        else:
            facts={}
            if args.facts:
                path=args.facts
                facts=json.loads(load_text(path,16*LIMITS["facts_chars"]))
            report=run(source,facts,fuel=args.fuel)
    except (OSError,ValueError,RecursionError) as exc:
        report=result("invalid",[],[],[diagnostic("CORE_INPUT",str(exc),"检查文件路径、编码、JSON结构与输入长度。",
                                               path=str(path))])
    if args.json:
        print(json.dumps(report,ensure_ascii=True,indent=2))
    else:
        print(report["status"])
        for s in report["statements"]:
            print(f"{s['line']}:{s['column']}  {s['kind']} {s['name']}  {s['status']}  {s['detail']}")
        for d in report["diagnostics"]:
            loc=d.get("path") or f"{d['line']}:{d['column']}"
            print(f"{loc}  {d['code']}  {d['message']}  {d['hint']}")
    return {"passed":0,"failed":1,"invalid":2,"inconclusive":3}[report["status"]]


if __name__=="__main__":
    raise SystemExit(main())
