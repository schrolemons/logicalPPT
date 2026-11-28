"use strict";

const path = require("node:path");
const vscode = require("vscode");
const backend = require("./backend");
const features = require("./features");

const language = "pptlogic-rules";
const sourceName = "PPTLogic";

function activate(context) {
  const diagnostics = vscode.languages.createDiagnosticCollection(language);
  const documents = new Map();
  const runtime = context.extensionMode === vscode.ExtensionMode.Development
    ? path.resolve(context.extensionPath, "../../scripts/lint_logic.py")
    : context.asAbsolutePath("runtime/lint_logic.py");
  const key = document => document.uri.toString();
  const span = (document, item) => {
    const { start, end } = features.range(document, item);
    return new vscode.Range(start.line, start.character, end.line, end.character);
  };
  const assign = (document, report) => {
    diagnostics.set(document.uri, report.diagnostics.map(item => {
      const severity = item.severity === "warning" ? vscode.DiagnosticSeverity.Warning : vscode.DiagnosticSeverity.Error;
      const message = "[" + item.stage + "] " + item.message + "\n期望 " + String(item.expected) + "\n建议 " + item.hint;
      const diagnostic = new vscode.Diagnostic(span(document, item), message, severity);
      diagnostic.source = sourceName;
      diagnostic.code = item.code;
      return diagnostic;
    }));
  };
  const close = document => {
    const state = documents.get(key(document));
    if (state) {
      clearTimeout(state.timer);
      state.controller?.abort();
      documents.delete(key(document));
    }
    diagnostics.delete(document.uri);
  };
  const check = document => {
    const id = key(document);
    const current = documents.get(id);
    if (current?.version === document.version && current.pending) return current.pending;
    if (current) {
      clearTimeout(current.timer);
      current.controller?.abort();
    }
    const state = { version: document.version, controller: new AbortController() };
    documents.set(id, state);
    state.pending = backend.analyze(runtime, document.uri.fsPath || id, document.getText(), state.controller.signal)
      .then(report => {
        if (documents.get(id) !== state || document.version !== state.version) return;
        assign(document, report);
        return report;
      })
      .catch(error => {
        if (documents.get(id) !== state || document.version !== state.version || state.controller.signal.aborted) return;
        const fault = new vscode.Diagnostic(new vscode.Range(0, 0, 0, 0), error.message, vscode.DiagnosticSeverity.Error);
        fault.code = "IDE_BACKEND";
        fault.source = sourceName;
        diagnostics.set(document.uri, [fault]);
      });
    return state.pending;
  };
  const schedule = document => {
    if (document.languageId !== language) return;
    close(document);
    documents.set(key(document), { version: document.version, timer: setTimeout(() => check(document), 160) });
  };
  const currentReport = async document => {
    const version = document.version;
    const report = await check(document);
    if (document.version === version && !document.isClosed) return report;
  };
  const selector = { language };
  context.subscriptions.push(
    diagnostics,
    { dispose() { for (const state of documents.values()) { clearTimeout(state.timer); state.controller?.abort(); } documents.clear(); } },
    vscode.workspace.onDidOpenTextDocument(schedule),
    vscode.workspace.onDidCloseTextDocument(close),
    vscode.workspace.onDidChangeTextDocument(event => schedule(event.document)),
    vscode.languages.registerCompletionItemProvider(selector, {
      async provideCompletionItems(document, position) {
        const offset = document.offsetAt(position);
        if (features.isProseAt(document.getText(), offset)) return;
        const report = await currentReport(document);
        if (!report) return;
        return features.entries(report).map(entry => {
          const kind = entry.category === "类型" ? vscode.CompletionItemKind.TypeParameter
            : entry.category === "常量" ? vscode.CompletionItemKind.Constant
            : entry.category === "语法形式" ? vscode.CompletionItemKind.Keyword : vscode.CompletionItemKind.Function;
          const item = new vscode.CompletionItem(entry.name, kind);
          item.detail = entry.category + " · " + entry.label;
          return item;
        });
      }
    }, "("),
    vscode.languages.registerSignatureHelpProvider(selector, {
      async provideSignatureHelp(document, position) {
        const source = document.getText();
        const offset = document.offsetAt(position);
        if (features.isProseAt(source, offset)) return;
        const call = features.callAt(source, offset);
        if (!call) return;
        const report = await currentReport(document);
        if (!report) return;
        const entry = features.entries(report).find(item => item.name === call.name);
        if (!entry) return;
        const signature = new vscode.SignatureInformation(entry.label, entry.category);
        signature.parameters = entry.params.map(label => new vscode.ParameterInformation(label));
        const help = new vscode.SignatureHelp();
        help.signatures = [signature];
        help.activeSignature = 0;
        help.activeParameter = Math.max(0, Math.min(call.argument, signature.parameters.length - 1));
        return help;
      }
    }, " ", "(", ")"),
    vscode.languages.registerHoverProvider(selector, {
      async provideHover(document, position) {
        const token = features.tokenAt(document.getText(), document.offsetAt(position));
        if (!token) return;
        const report = await currentReport(document);
        if (!report) return;
        const entry = features.entries(report).find(item => item.name === token.text);
        if (!entry) return;
        const content = new vscode.MarkdownString();
        content.appendText(entry.category);
        content.appendCodeblock(entry.label, "text");
        return new vscode.Hover(content, new vscode.Range(document.positionAt(token.start), document.positionAt(token.end)));
      }
    }),
    vscode.languages.registerDefinitionProvider(selector, {
      async provideDefinition(document, position) {
        const token = features.callNameAt(document.getText(), document.offsetAt(position));
        if (!token) return;
        const report = await currentReport(document);
        const definition = report?.symbols.find(symbol => symbol.name === token.text);
        if (definition) return new vscode.Location(document.uri, span(document, definition));
      }
    }),
    vscode.languages.registerCodeActionsProvider(selector, {
      async provideCodeActions(document, selected) {
        const report = await currentReport(document);
        if (!report) return;
        const fixes = [];
        for (const item of report.diagnostics) {
          if (!item.replacement || !item.actual) continue;
          const exact = span(document, item);
          if (!exact.intersection(selected) || document.getText(exact) !== item.actual) continue;
          const fix = new vscode.CodeAction("替换为 " + item.replacement, vscode.CodeActionKind.QuickFix);
          fix.edit = new vscode.WorkspaceEdit();
          fix.edit.replace(document.uri, exact, item.replacement);
          fix.diagnostics = diagnostics.get(document.uri)?.filter(d => d.code === item.code && d.range.isEqual(exact));
          fixes.push(fix);
        }
        return fixes;
      }
    }, { providedCodeActionKinds: [vscode.CodeActionKind.QuickFix] })
  );
  vscode.workspace.textDocuments.forEach(schedule);
}

module.exports = { activate };
