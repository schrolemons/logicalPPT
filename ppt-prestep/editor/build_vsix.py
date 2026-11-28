"""Build the offline VS Code package with Python's standard library."""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "editor/vscode"
sys.path.insert(0, str(ROOT / "scripts"))
import logic_core


def grammar():
    syntax = json.loads((SOURCE / "syntaxes/pptlogic.tmLanguage.json").read_text(encoding="utf-8"))
    catalog = logic_core.catalog()
    patterns = []
    for names, scope in [(catalog["forms"], "keyword.control"), (catalog["operations"], "support.function"),
                         (catalog["relations"], "support.function")]:
        group = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
        patterns.append({"match": r'(\()(\s*)(' + group + r')(?![^()\s;"])',
                         "captures": {"1": {"name": "punctuation.section.parens.begin.pptlogic"},
                                      "3": {"name": scope + ".pptlogic"}}})
    for names, scope in [(catalog["types"], "storage.type"), (catalog["literals"], "constant.language")]:
        group = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
        patterns.append({"name": scope + ".pptlogic", "match": r'(?<![^()\s;"])(' + group + r')(?![^()\s;"])'})
    syntax["patterns"][2:2] = patterns
    return (json.dumps(syntax, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def xml(tag, attributes, children):
    node = ET.Element(tag, attributes)
    node.extend(children)
    return node


def manifest(package):
    def prop(tag, content):
        node = ET.Element(tag)
        node.text = content
        return node

    metadata = xml("Metadata", {}, [
        xml("Identity", {"Language": "en-US", "Id": package["name"], "Version": package["version"],
                         "Publisher": package["publisher"]}, []),
        prop("DisplayName", package["displayName"]), prop("Description", package["description"]),
        prop("Categories", ",".join(package["categories"])),
        xml("Properties", {}, [xml("Property", {"Id": "Microsoft.VisualStudio.Code.Engine",
                                                  "Value": package["engines"]["vscode"]}, [])])
    ])
    installation = xml("Installation", {}, [xml("InstallationTarget", {"Id": "Microsoft.VisualStudio.Code"}, [])])
    assets = xml("Assets", {}, [xml("Asset", {"Type": "Microsoft.VisualStudio.Code.Manifest",
                                              "Path": "extension/package.json", "Addressable": "true"}, []),
                                xml("Asset", {"Type": "Microsoft.VisualStudio.Services.Content.Details",
                                              "Path": "extension/README.md", "Addressable": "true"}, [])])
    return ET.tostring(xml("PackageManifest", {
        "Version": "2.0.0", "xmlns": "http://schemas.microsoft.com/developer/vsx-schema/2011"
    }, [metadata, installation, assets]), encoding="utf-8", xml_declaration=True)


def build(output):
    package = json.loads((SOURCE / "package.json").read_text(encoding="utf-8"))
    content_types = xml("Types", {"xmlns": "http://schemas.openxmlformats.org/package/2006/content-types"}, [
        xml("Default", {"Extension": ext, "ContentType": media}, []) for ext, media in
        {"vsixmanifest": "text/xml", "js": "application/javascript", "json": "application/json",
         "py": "text/plain", "md": "text/markdown"}.items()
    ])
    files = {
        "[Content_Types].xml": ET.tostring(content_types, encoding="utf-8", xml_declaration=True),
        "extension.vsixmanifest": manifest(package),
        "extension/syntaxes/pptlogic.tmLanguage.json": grammar(),
        "extension/README.md": (ROOT / "references/editor.md").read_bytes()
    }
    for filename in ("package.json", "language-configuration.json", "extension.js", "backend.js", "features.js"):
        files["extension/" + filename] = (SOURCE / filename).read_bytes()
    for filename in ("logic_core.py", "lint_logic.py"):
        files["extension/runtime/" + filename] = (ROOT / "scripts" / filename).read_bytes()
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w") as archive:
        for name, content in sorted(files.items()):
            member = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.compress_type = zipfile.ZIP_DEFLATED
            member.external_attr = 0o100644 << 16
            archive.writestr(member, content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="构建离线编辑器扩展")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.output)
    print(args.output)
