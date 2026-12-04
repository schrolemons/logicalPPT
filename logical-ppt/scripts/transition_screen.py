"""Source-ordered slide text evidence; screen excerpts never include notes or alt text."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import posixpath
from tempfile import NamedTemporaryFile
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import ZipFile


class InputError(ValueError):
    pass


def string(value):
    return isinstance(value, str) and bool(value.strip())


def obj(value, where):
    if not isinstance(value, dict):
        raise InputError(f"{where} must be an object")
    return value


def array(value, where):
    if not isinstance(value, list):
        raise InputError(f"{where} must be a list")
    return value


def norm(value):
    return "".join(unicodedata.normalize("NFKC", value).split()).casefold()


def contains(line, quote):
    return string(line) and string(quote) and norm(quote) in norm(line)


def present(lines, quote):
    return any(contains(line, quote) for line in lines)


def read(path):
    def unique(pairs):
        data = {}
        for key, val in pairs:
            if key in data:
                raise InputError(f"duplicate JSON key: {key}")
            data[key] = val
        return data
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf8", delete=False) as out:
        json.dump(result, out, indent=2, ensure_ascii=False)
        out.write("\n")
        tmp = out.name
    os.replace(tmp, path)


def screens(pages, legacy=False):
    rows = array(pages, "pages")
    if not rows:
        raise InputError("pages must contain at least one slide")
    screen = {}
    for i, page in enumerate(rows):
        page = obj(page, f"pages[{i}]")
        pid = page.get("id")
        if not string(pid) or pid in screen:
            raise InputError(f"empty or duplicate page id at pages[{i}]")
        if legacy:
            lines = page.get("screen")
            if isinstance(lines, str):
                lines = [lines]
        else:
            blocks = array(page.get("blocks"), f"{pid}.blocks")
            lines = [page.get("title")] + [obj(b, f"{pid}.block").get("anchor") for b in blocks]
        if not isinstance(lines, list) or any(not string(s) for s in lines) or not lines:
            raise InputError(f"{pid}: screen needs nonempty strings")
        screen[pid] = lines
    return screen


def adjacent(screen):
    ids = list(screen)
    return list(zip(ids, ids[1:]))


def indexed_edges(items, screen, strict=True):
    edges = {}
    expected = adjacent(screen)
    for edge in array(items, "edges"):
        edge = obj(edge, "edge")
        pair = (edge.get("from"), edge.get("to"))
        if not all(string(s) for s in pair) or pair not in expected or pair in edges:
            raise InputError(f"duplicate or non-adjacent edge {pair}")
        edges[pair] = edge
    if strict and len(expected) != len(edges):
        raise InputError(f"missing adjacent edge(s): {[p for p in expected if p not in edges]}")
    return edges


def pptx_lines(path, include_graphics=False):
    """Keep paragraph boundaries, hide non-displayed shapes and fully off-slide boxes."""
    def paragraphs(shape):
        # Text runs can split a word. Explicit paragraph breaks delimit witnesses.
        for par in shape.findall(".//{*}p"):
            value = "".join(t.text or "" for t in par.findall(".//{*}t"))
            if value.strip():
                yield value

    def walk(node, size, group=False):
        local = node.tag.rsplit("}", 1)[-1]
        if local in {"sp", "cxnSp", "graphicFrame", "grpSp", "pic", "contentPart"}:
            props = next((n for n in node if n.tag.rsplit("}", 1)[-1].startswith("nv")), None)
            nv = props.find("{*}cNvPr") if props is not None else None
            if nv is not None and nv.get("hidden", "").lower() in {"true", "1"}:
                return
            xf = node.find("{*}spPr/{*}xfrm")
            if xf is None:
                xf = node.find("{*}xfrm")
            if size and xf is not None and not group:
                off, ext = xf.find("{*}off"), xf.find("{*}ext")
                if off is not None and ext is not None:
                    x, y = int(off.get("x")), int(off.get("y"))
                    w, h = int(ext.get("cx")), int(ext.get("cy"))
                    if x >= size[0] or y >= size[1] or x+w <= 0 or y+h <= 0:
                        return
            if local != "grpSp":
                lines = list(paragraphs(node))
                if include_graphics and not lines and local in {"pic", "graphicFrame", "contentPart"}:
                    yield f"[{local} {nv.get('id', '?') if nv is not None else '?'}]"
                yield from lines
                return
            group = True
        if local in {"extLst", "AlternateContent", "custDataLst"}:
            # Do not count metadata, alternate renditions, or embedded notes as visible words.
            return
        for child in node:
            yield from walk(child, size, group)

    with ZipFile(path) as z:
        tree = ET.fromstring(z.read("ppt/presentation.xml"))
        rel = ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
        paths = {x.get("Id"): x.get("Target") for x in rel}
        size_el = tree.find("{*}sldSz")
        size = (int(size_el.get("cx")), int(size_el.get("cy"))) if size_el is not None else None
        slides = []
        for entry in tree.findall(".//{*}sldId"):
            rid = next((v for k, v in entry.attrib.items() if k.endswith("}id")), None)
            target = paths[rid]
            part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("ppt", target))
            slide = ET.fromstring(z.read(part))
            if slide.get("show", "").lower() in {"0", "false"}:
                continue
            sp_tree = slide.find("{*}cSld/{*}spTree")
            if sp_tree is not None:
                lines = list(walk(sp_tree, size))
            else:
                # Existing unnamespaced unit-test fixture uses <sld><t>screen</t></sld>.
                lines = [t.text for t in slide.findall("./t") if t.text] if slide.tag == "sld" else []
            slides.append(lines)
        return slides


def projected(path, screen):
    lines = pptx_lines(path)
    if len(lines) != len(screen):
        raise InputError(f"PPTX has {len(lines)} shown pages; screen inventory has {len(screen)}")
    return dict(zip(screen, lines))
