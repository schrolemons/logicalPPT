"use strict";

// Run the packaged extension's actual registered providers against the subset
// of the VS Code API they consume. The Python child process is real.
const assert = require("node:assert/strict");
const Module = require("node:module");
const path = require("node:path");
const root = path.resolve(process.argv[2]);
const features = require(path.join(root, "features"));
const registrations = {};
const diagnostics = new Map();
const dispose = () => {};

class Range {
  constructor(...args) {
    if (args.length === 2) [this.start, this.end] = args;
    else {
      this.start = { line: args[0], character: args[1] };
      this.end = { line: args[2], character: args[3] };
    }
  }
  isEqual(other) { return JSON.stringify(this) === JSON.stringify(other); }
  intersection(other) {
    const compare = (a, b) => a.line - b.line || a.character - b.character;
    if (compare(this.end, other.start) >= 0 && compare(this.start, other.end) <= 0) return this;
  }
}

class Named {
  constructor(label, kind) { this.label = label; this.kind = kind; }
}
const languages = { createDiagnosticCollection: () => ({
  get: uri => diagnostics.get(uri), set: (uri, list) => diagnostics.set(uri, list),
  delete: uri => diagnostics.delete(uri), dispose
}) };
for (const name of ["CompletionItem", "SignatureHelp", "Hover", "Definition", "CodeActions"]) {
  languages["register" + name + "Provider"] = (selector, provider) => {
    assert.equal(selector.language, "pptlogic-rules");
    registrations[name] = provider;
    return { dispose };
  };
}
const events = {};
const workspace = { textDocuments: [] };
for (const name of ["Open", "Change", "Close"]) {
  workspace["onDid" + name + "TextDocument"] = fn => { events[name] = fn; return { dispose }; };
}
const api = {
  languages, workspace, Range, ExtensionMode: { Development: 2 }, DiagnosticSeverity: { Error: 0, Warning: 1 },
  Diagnostic: class { constructor(range, message, severity) { Object.assign(this, { range, message, severity }); } },
  CompletionItem: Named, CompletionItemKind: { Constant: 1, TypeParameter: 2, Function: 3, Keyword: 4 },
  SignatureHelp: class {}, SignatureInformation: Named, ParameterInformation: Named,
  MarkdownString: class { constructor() { this.value = ""; } appendText(s) { this.value += s; } appendCodeblock(s) { this.value += s; } },
  Hover: class { constructor(contents, range) { Object.assign(this, { contents, range }); } },
  Location: class { constructor(uri, range) { Object.assign(this, { uri, range }); } },
  CodeActionKind: { QuickFix: "quickfix" }, CodeAction: Named,
  WorkspaceEdit: class { replace(uri, range, replacement) { this.change = { uri, range, replacement }; } }
};
const load = Module._load;
Module._load = function(id, ...args) { return id === "vscode" ? api : load.call(this, id, ...args); };
const extension = require(path.join(root, "extension.js"));
Module._load = load;

class TextDocument {
  constructor(text) {
    this.text = text;
    this.uri = { fsPath: "虚拟目录/有 空格;$(abc).pptl", toString: () => "untitled:pptl-smoke" };
    this.languageId = "pptlogic-rules";
    this.version = 1;
    this.isClosed = false;
  }
  get lineCount() { return this.text.split("\n").length; }
  lineAt(row) { return { text: this.text.split("\n")[row].replace(/\r$/u, "") }; }
  positionAt(offset) {
    const lines = this.text.slice(0, offset).split("\n");
    return { line: lines.length - 1, character: lines[lines.length - 1].length };
  }
  offsetAt(pos) {
    return this.text.split("\n").slice(0, pos.line).reduce((n, line) => n + line.length + 1, 0) + pos.character;
  }
  getText(range) { return range ? this.text.slice(this.offsetAt(range.start), this.offsetAt(range.end)) : this.text; }
}

async function main() {
  const context = { extensionPath: root, extensionMode: 1, subscriptions: [], asAbsolutePath: rel => path.join(root, rel) };
  extension.activate(context);
  const doc = new TextDocument([
    "(func 加一 ((n int)) int (inc n))",
    '(assert "🧪;引文" (eq (incc 2) (加一 2)))',
    '(assert "期望布尔" 1)',
    '; (incc "fake")'
  ].join("\r\n"));
  events.Open(doc);
  const position = (text, nth = 0, inside = 0) => {
    let i = -1;
    for (let count = 0; count <= nth; count++) i = doc.text.indexOf(text, i + 1);
    assert.notEqual(i, -1, text);
    return doc.positionAt(i + inside);
  };
  const values = await registrations.CompletionItem.provideCompletionItems(doc, position("(incc ", 0, 1));
  assert.ok(values.some(item => item.label === "加一" && item.detail.includes("n int")));
  assert.ok(values.some(item => item.label === "node" && item.detail.includes("str")));
  const problems = diagnostics.get(doc.uri);
  assert.equal(problems.length, 2);
  const typo = problems.find(item => item.code === "CORE_SYMBOL_UNDEFINED");
  assert.equal(doc.getText(typo.range), "incc");
  assert.deepEqual(typo.range.start, position("incc"));
  assert.equal(doc.getText(problems.find(item => item.code === "CORE_TYPE").range), "1");
  const signature = await registrations.SignatureHelp.provideSignatureHelp(doc, position("(加一 2)", 0, 4));
  assert.ok(signature.signatures[0].label.includes("n int"));
  const nested = await registrations.SignatureHelp.provideSignatureHelp(doc, position(" (加一 2)", 0, 1));
  assert.equal(nested.activeParameter, 1);
  assert.equal(nested.signatures[0].parameters.length, 2);
  const hover = await registrations.Hover.provideHover(doc, position("加一", 1));
  assert.equal(doc.getText(hover.range), "加一");
  assert.ok(hover.contents.value.includes("n int"));
  const def = await registrations.Definition.provideDefinition(doc, position("加一", 1));
  assert.deepEqual(def.range.start, position("加一", 0));
  assert.equal(doc.getText(def.range), "加一");
  assert.equal(await registrations.Hover.provideHover(doc, position("incc", 1)), undefined);
  assert.equal(await registrations.CompletionItem.provideCompletionItems(doc, position("引文", 0, 1)), undefined);
  const fixes = await registrations.CodeActions.provideCodeActions(doc, typo.range);
  assert.equal(fixes.length, 1);
  assert.equal(fixes[0].edit.change.replacement, "inc");
  assert.equal(await registrations.Definition.provideDefinition(doc, position("incc", 1)), undefined);
  assert.equal(features.isProseAt('"unclosed\n(inc ', 10), false);
  assert.equal(features.isProseAt('";\\\"" ', 6), false);
  assert.equal(features.isProseAt('; 注释', 4), true);
  const lines = doc.text.split("\r\n");
  doc.text = [lines[0], lines[1].replace("incc", "inc"), '(assert "期望布尔" true)'].join("\r\n");
  doc.version++;
  events.Change({ document: doc });
  await registrations.CompletionItem.provideCompletionItems(doc, position("(inc ", 0, 1));
  assert.deepEqual(diagnostics.get(doc.uri), []);
  events.Close(doc);
  assert.equal(diagnostics.has(doc.uri), false);
  context.subscriptions.forEach(item => item.dispose());
  process.stdout.write("packaged providers, live Python diagnostics, ranges, completion, signature, hover, F12 and quick fix passed\n");
}

main().catch(error => { process.stderr.write(String(error.stack) + "\n"); process.exitCode = 1; });
