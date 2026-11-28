"""Check lint CLI, release-package integrity and the registered VS Code providers."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
LINT = ROOT / "scripts/lint_logic.py"
BUILD = ROOT / "editor/build_vsix.py"
NODE_TEST = ROOT / "editor/tests/host-smoke.js"


def invoke(args, data=None):
    return subprocess.run(args, input=data, capture_output=True, timeout=25, check=False)


class LintTests(unittest.TestCase):
    def check_buffer(self, source):
        data = source.encode("utf-8") if isinstance(source, str) else source
        proc = invoke([sys.executable, "-I", "-B", LINT, "--format", "json", "--filename=临时目录/A B.pptl", "-"], data)
        report = json.loads(proc.stdout)
        self.assertEqual("临时目录/A B.pptl", report["file"])
        self.assertEqual("pptlogic-lint/1", report["schema"])
        return proc.returncode, report

    def test_valid_program_and_catalog(self):
        code, report = self.check_buffer('(func 屏显 ((s str)) bool (frame s))\n(assert "示例" (屏显 "p1"))')
        self.assertEqual(0, code)
        self.assertEqual([], report["diagnostics"])
        self.assertEqual("屏显", report["symbols"][0]["name"])
        self.assertEqual("bool", report["symbols"][0]["returns"])
        self.assertEqual(["str"], report["catalog"]["relations"]["frame"]["args"])

    def test_independent_errors_and_positions(self):
        line = '(assert "🧪" (eq (incc 1) (inc 1)))'
        code, report = self.check_buffer(line + '\r\n(assert "类型" 1)\r\n(assert "参数" (eq 1))')
        self.assertEqual(2, code)
        self.assertEqual("invalid", report["status"])
        errors = {error["code"]: error for error in report["diagnostics"]}
        self.assertEqual({"CORE_SYMBOL_UNDEFINED", "CORE_TYPE", "CORE_ARITY"}, set(errors))
        typo = errors["CORE_SYMBOL_UNDEFINED"]
        start = line.index("incc") + 1
        self.assertEqual((1, start, 1, start + 4), tuple(typo[k] for k in ("line","column","end_line","end_column")))
        self.assertEqual("inc", typo["replacement"])
        self.assertEqual(2, errors["CORE_ARITY"]["expected"])
        self.assertEqual("bool", errors["CORE_TYPE"]["expected"])
        self.assertEqual({"semantic"}, {error["stage"] for error in errors.values()})
        for error in errors.values():
            self.assertEqual(report["file"], error["file"])
            self.assertTrue(all(error[k] for k in ("cause", "expected", "hint", "message")))

    def test_malformed_syntax_and_unreadable_input(self):
        code, report = self.check_buffer(')\n(assert "错" true')
        self.assertEqual(2, code)
        self.assertEqual(["CORE_SYNTAX_CLOSE","CORE_SYNTAX_OPEN"], [e["code"] for e in report["diagnostics"]])
        self.assertTrue(all(e["stage"] == "syntax" and e["end_column"] == 2 for e in report["diagnostics"]))
        code, report = self.check_buffer(b"\xff\xfe")
        self.assertEqual(2, code)
        self.assertEqual("IDE_INPUT_READ", report["diagnostics"][0]["code"])
        self.assertIsNone(report["diagnostics"][0]["line"])

    def test_static_check_never_runs_assertions(self):
        code, report = self.check_buffer('(func loop ((a int)) bool (loop a))\n(assert "循环" (loop 1))\n(assert false)')
        self.assertEqual(0, code)
        self.assertEqual([], report["diagnostics"])

    def test_path_with_spaces_and_friendly_text(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "失配 (2).pptl"
            source.write_text('(assert "标签" (incc 1))', encoding="utf-8-sig")
            proc = invoke([sys.executable, "-I", "-B", LINT, source])
            self.assertEqual(2, proc.returncode)
            text = proc.stdout.decode("utf-8")
            for value in (str(source), "CORE_SYMBOL_UNDEFINED", "semantic", "inc", "建议", "期望"):
                self.assertIn(value, text)


class EditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.folder = Path(cls.temp.name)
        cls.vsix = cls.folder / "rules.vsix"
        proc = invoke([sys.executable, "-I", "-B", BUILD, "-o", cls.vsix])
        if proc.returncode:
            raise AssertionError(proc.stderr.decode("utf-8", errors="replace"))
        with zipfile.ZipFile(cls.vsix) as archive:
            if archive.testzip() is not None:
                raise AssertionError("Invalid CRC")
            archive.extractall(cls.folder)

    def test_vsix_manifest_grammar_and_shared_core(self):
        ns = {"vs": "http://schemas.microsoft.com/developer/vsx-schema/2011"}
        manifest = ET.parse(self.folder / "extension.vsixmanifest")
        identity = manifest.find(".//vs:Identity", ns)
        package_root = self.folder / "extension"
        package = json.loads((package_root / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(package["name"], identity.get("Id"))
        self.assertEqual(package["version"], identity.get("Version"))
        self.assertEqual(package["publisher"], identity.get("Publisher"))
        for asset in manifest.findall(".//vs:Asset", ns):
            self.assertTrue((self.folder / asset.get("Path")).is_file(), asset.get("Path"))
        self.assertTrue((package_root / package["main"]).is_file())
        self.assertEqual([".pptl"], package["contributes"]["languages"][0]["extensions"])
        scope = package["contributes"]["grammars"][0]
        grammar = json.loads((package_root / scope["path"]).read_text(encoding="utf-8"))
        self.assertEqual(scope["scopeName"], grammar["scopeName"])
        self.assertTrue(any("frame" in p.get("match", "") for p in grammar["patterns"]))
        self.assertTrue(any("inc" in p.get("match", "") for p in grammar["patterns"]))
        for name in ("lint_logic.py", "logic_core.py"):
            self.assertEqual((ROOT / "scripts" / name).read_bytes(), (package_root / "runtime" / name).read_bytes())

    def test_real_packaged_javascript_providers(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "编辑器行为复验需要Node.js。")
        proc = invoke([node, NODE_TEST, self.folder / "extension"])
        self.assertEqual(0, proc.returncode, proc.stderr.decode("utf-8", errors="replace"))
        self.assertIn(b"quick fix passed", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
