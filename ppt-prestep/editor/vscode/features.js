"use strict";

// This scanner supplies cursor context, including when a form is half written.
// Only the Python core determines whether a program is valid.
function tokens(source, limit = source.length) {
  const result = [];
  let pos = 0;
  while (pos < limit) {
    const start = pos;
    const ch = source[pos++];
    if (/\s/u.test(ch)) continue;
    let kind = "atom";
    if (ch === ";") {
      kind = "comment";
      while (pos < limit && !/[\r\n]/u.test(source[pos])) pos++;
    } else if (ch === '"') {
      kind = "string";
      while (pos < limit) {
        const next = source[pos++];
        if (next === "\\" && pos < limit && !/[\r\n]/u.test(source[pos])) pos++;
        else if (next === '"') break;
        else if (next === "\r" || next === "\n") { pos--; break; }
      }
    } else if (ch === "(" || ch === ")") {
      kind = ch;
    } else {
      while (pos < limit && !/[()\s;"]/u.test(source[pos])) pos++;
    }
    result.push({ kind, text: source.slice(start, pos), start, end: pos });
  }
  return result;
}

function tokenAt(source, offset) {
  const items = tokens(source);
  const token = items.find(t => t.start <= offset && offset < t.end);
  if (token) return token.kind === "atom" ? token : undefined;
  const previous = items.find(t => t.kind === "atom" && t.end === offset);
  return previous;
}

function callNameAt(source, offset) {
  const items = tokens(source).filter(item => item.kind !== "comment");
  const index = items.findIndex(item => item.start <= offset && offset < item.end);
  const token = items[index];
  if (token?.kind !== "atom") return undefined;
  if (items[index - 1]?.kind === "(") return token;
  if (items[index - 2]?.kind === "(" && items[index - 1]?.text === "func") return token;
}

function callAt(source, offset) {
  const stack = [];
  for (const token of tokens(source, offset)) {
    if (token.kind === "comment") continue;
    if (token.kind === "(") {
      if (stack.length) stack[stack.length - 1].args.push(token);
      stack.push({ name: undefined, args: [] });
    } else if (token.kind === ")") {
      stack.pop();
    } else if (stack.length) {
      const frame = stack[stack.length - 1];
      if (frame.name === undefined) frame.name = token.text;
      else frame.args.push(token);
    }
  }
  const frame = stack.pop();
  if (!frame || !frame.name) return undefined;
  const last = frame.args[frame.args.length - 1];
  const inside = last && last.end === offset && last.kind !== "(";
  return { name: frame.name, argument: Math.max(0, frame.args.length - (inside ? 1 : 0)) };
}

function isProseAt(source, offset) {
  const previous = tokens(source, offset).pop();
  if (!previous || previous.end !== offset) return false;
  if (previous.kind === "comment") return true;
  if (previous.kind !== "string") return false;
  // A quote is closed only after an even run of preceding backslashes.
  if (previous.text.length < 2 || !previous.text.endsWith('"')) return true;
  let slash = previous.text.length - 2;
  while (slash >= 0 && previous.text[slash] === "\\") slash--;
  return (previous.text.length - 2 - slash) % 2 === 1;
}

// The core reports 1-based Unicode code points. VS Code requests UTF-16 code
// units and 0-based coordinates. Only source-relative positions are converted.
const documentColumns = new WeakMap();

function point(document, line, column) {
  const row = Math.min(document.lineCount - 1, Math.max(0, (line || 1) - 1));
  let cache = documentColumns.get(document);
  if (!cache || cache.version !== document.version) {
    cache = { version: document.version, rows: new Map() };
    documentColumns.set(document, cache);
  }
  let data = cache.rows.get(row);
  if (!data) {
    const content = document.lineAt(row).text;
    const offsets = [];
    if (/[\u{10000}-\u{10FFFF}]/u.test(content)) {
      let offset = 0;
      offsets.push(0);
      for (const character of content) { offset += character.length; offsets.push(offset); }
    }
    data = { length: content.length, offsets };
    cache.rows.set(row, data);
  }
  const index = Math.max(0, (column || 1) - 1);
  const character = data.offsets.length ? data.offsets[Math.min(index, data.offsets.length - 1)] : Math.min(index, data.length);
  return { line: row, character };
}

function range(document, item) {
  return { start: point(document, item.line, item.column),
    end: point(document, item.end_line || item.line, item.end_column || item.column) };
}

function entries(report) {
  const values = [];
  const catalog = report.catalog;
  for (const [name, info] of Object.entries(catalog.forms)) {
    values.push({ name, category: "语法形式", label: info, params: [] });
  }
  for (const [category, table] of [["内置操作", catalog.operations], ["事实谓词", catalog.relations]]) {
    for (const [name, info] of Object.entries(table)) {
      const params = info.args.map((type, index) => "arg" + (index + 1) + " " + type);
      values.push({ name, category, label: "(" + [name, ...params].join(" ") + ") → " + info.returns, params });
    }
  }
  for (const symbol of report.symbols) {
    const params = symbol.params.map(param => param.name + " " + param.type);
    values.push({ name: symbol.name, category: "当前文件函数", label: "(" + [symbol.name, ...params].join(" ") + ") → " + symbol.returns,
      params, symbol });
  }
  for (const name of catalog.types) values.push({ name, category: "类型", label: name, params: [] });
  for (const name of catalog.literals) values.push({ name, category: "常量", label: name, params: [] });
  return values;
}

module.exports = { callAt, callNameAt, entries, isProseAt, point, range, tokenAt };
