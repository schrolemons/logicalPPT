"""Offline diagnostics and editor metadata for the same core used by pptlogic.pyz."""

import argparse
import io
import json
import sys
from pathlib import Path

# The packaged editor uses python -I, which leaves the script directory off sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import logic_core


def diagnostic_stage(code):
    if "LIMIT" in code:
        return "resource"
    if any(part in code for part in ("SYNTAX", "PARSE", "LEX")):
        return "syntax"
    if code.startswith("IDE_INPUT"):
        return "input"
    return "semantic"


def fallback_advice(code):
    expected_by_code = {
        "CORE_SYNTAX_OPEN": "与左括号配对的右括号",
        "CORE_SYNTAX_CLOSE": "成对的括号",
        "CORE_SYNTAX_STRING": "成对的双引号和有效的JSON字符串转义",
        "CORE_SYNTAX_TOKEN": "标识符、整数、字符串、布尔值或括号",
        "CORE_SYNTAX_CALL": "以函数名或原语名开头的调用",
        "CORE_SYNTAX_LABEL": "断言标签字符串和布尔表达式",
        "CORE_SYNTAX_PARAM": "一对参数名和类型",
        "CORE_SYNTAX_PARAMS": "括号包围的参数声明列表",
        "CORE_SYNTAX_TOP": "合法的顶层函数或断言",
        "CORE_SYMBOL_DUPLICATE": "在此作用域内唯一的名字",
        "CORE_SYMBOL_NAME": "合法且未被保留的标识符",
        "CORE_TYPE_NAME": "已声明的参数或返回类型",
        "CORE_NO_ASSERT": "至少一条断言"
    }
    if code in expected_by_code:
        return expected_by_code[code], "按提示修正规则后重新检查。"
    if "ARITY" in code:
        return "与函数签名相符的参数个数", "对照函数签名补全或移除参数。"
    if "TYPE" in code:
        return "与声明相符的类型", "检查调用位置的参数类型和函数返回类型。"
    if "SYMBOL" in code:
        return "当前作用域内已声明的名字", "检查拼写或补上声明。"
    if "LIMIT" in code:
        return "在解释器允许的资源范围内", "根据诊断给出的限制缩小输入。"
    if diagnostic_stage(code) == "syntax":
        return "合法的规则表达式", "检查诊断位置及之前最近的括号、引号和声明。"
    return "符合规则语言的声明或表达式", "根据错误原因核对标出位置的声明或表达式。"


def make_report(source, filename):
    result = logic_core.analyze(source)
    catalog = logic_core.catalog()
    symbols = result.get("symbols", [])
    diagnostics = []
    for item in result["diagnostics"]:
        entry = dict(item)
        code = entry["code"]
        expected, hint = fallback_advice(code)
        entry.update(file=filename, stage=entry.get("stage") or diagnostic_stage(code))
        if entry.get("expected") is None:
            entry["expected"] = expected
        entry["hint"] = entry.get("hint") or hint
        entry["cause"] = entry["message"]
        diagnostics.append(entry)
    return {"schema": "pptlogic-lint/1", "file": filename, "status": result["status"],
            "positions": "1-based Unicode code points, end exclusive", "diagnostics": diagnostics,
            "symbols": symbols, "catalog": catalog}


def input_failure(filename, error):
    return {"schema": "pptlogic-lint/1", "file": filename, "status": "invalid",
            "positions": "1-based Unicode code points, end exclusive",
            "diagnostics": [{"file": filename, "code": "IDE_INPUT_READ", "severity": "error",
                             "stage": "input", "cause": str(error), "message": str(error),
                             "line": None, "column": None, "end_line": None, "end_column": None,
                             "expected": "可读取的UTF-8规则源文件", "hint": "检查路径、读权限和文件编码。"}],
            "symbols": [], "catalog": logic_core.catalog()}


def display(report):
    if not report["diagnostics"]:
        return f"{report['file']} · 静态检查通过"
    messages = []
    for item in report["diagnostics"]:
        location = item["file"]
        if item.get("line") is not None:
            location += f":{item['line']}:{item['column']}-{item['end_line']}:{item['end_column']}"
        messages.append(f"{location} [{item['stage']}/{item['code']}] {item['message']}\n"
                        f"  期望 {item['expected']}\n  建议 {item['hint']}")
    return "\n".join(messages)


def main(argv=None):
    parser = argparse.ArgumentParser(description="静态检查.pptl规则源文件")
    parser.add_argument("source", help="规则文件，或用 - 从标准输入读取")
    parser.add_argument("--filename", help="给标准输入指定显示或诊断用文件名")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    filename = args.filename or ("<stdin>" if args.source == "-" else args.source)
    try:
        limit = logic_core.LIMITS["source"] + 1
        if args.source == "-":
            stream = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8-sig", newline="")
            source = stream.read(limit)
        else:
            with Path(args.source).open(encoding="utf-8-sig", newline="") as stream:
                source = stream.read(limit)
        report = make_report(source, filename)
    except (UnicodeError, OSError) as error:
        report = input_failure(filename, error)
    output = json.dumps(report, ensure_ascii=False) if args.format == "json" else display(report)
    sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    return 2 if any(item["severity"] == "error" for item in report["diagnostics"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
