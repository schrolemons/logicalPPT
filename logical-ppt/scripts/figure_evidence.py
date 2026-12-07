"""Check selected visual evidence against the packaged, editable slide objects.

python -B scripts/figure_evidence.py --manifest visual.json --pptx talk.pptx --receipt visual.receipt.json

Miniature manifest (paths are relative to the manifest, slide numbers include hidden slides):
{"pages":[{"slide":5,"title":"选择下一条边","stage":{"text":"选择"},
 "figures":[{"kind":"original","pdf":"paper.pdf","pdf_sha256":"<64 hex>",
 "page":3,"reference":"Fig. 2(a)","crop":"fig2a.png","crop_sha256":"<64 hex>"}],
 "diagrams":[{"kind":"flow","entities":["候选边","生成树"],
 "edges":[{"from":"候选边","to":"生成树","label":"加入最小边"}]}]}]}

Only request position when the author specifies it. 'sequence' accepts messages between
participant lanes. 'graph' also accepts undirected editable lines. Use 'redraw' with
pdf, pdf_sha256, page, reference and reason, plus an editable diagram on the same slide,
when the original gives the mechanism in prose, equations or pseudocode. Record only
relations the audience needs to read. Numbers, symbol names and references are chosen
from the paper. A source reviewer must compare each reference crop with its PDF first.
Hashes preserve that review's inputs. They cannot judge scientific interpretation.

Exit 0 = checked witnesses passed, 1 = failed, 2 = incomplete/unassessed.
"""
import argparse
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import posixpath
import re
import struct
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from transition_screen import InputError, array, digest, norm, obj, read, save, string


def local(node):
    return node.tag.rsplit("}", 1)[-1]


def truth(value):
    return str(value).lower() in {"true", "1", "on"}


def attr(node, name):
    return next((v for k, v in node.attrib.items() if k.rsplit("}", 1)[-1] == name), None)


def rels(archive, part):
    directory, name = posixpath.split(part)
    key = posixpath.join(directory, "_rels", name + ".rels")
    if key not in archive.namelist():
        return {}
    result = {}
    for rel in ET.fromstring(archive.read(key)):
        if rel.get("TargetMode", "").lower() == "external":
            continue
        target = unquote(rel.attrib["Target"])
        path = target.lstrip("/") if target.startswith("/") else posixpath.join(directory, target)
        result[rel.attrib["Id"]] = (rel.get("Type", "").rsplit("/", 1)[-1], posixpath.normpath(path))
    return result


def transform(xf, group=False):
    """Affine map from the local geometry to its parent's EMU coordinates."""
    def pair(kind, keys):
        el = xf.find("{*}" + kind)
        if el is None:
            raise InputError(f"missing {kind} in drawing transform")
        return tuple(float(el.attrib[k]) for k in keys)
    x, y = pair("off", ("x", "y"))
    w, h = pair("ext", ("cx", "cy"))
    ox, oy = pair("chOff", ("x", "y")) if group else (0, 0)
    cw, ch = pair("chExt", ("cx", "cy")) if group else (1, 1)
    if not cw or not ch:
        raise InputError("group has an empty child coordinate extent")
    angle = math.radians(float(xf.get("rot", 0)) / 60000)
    cs, sn = math.cos(angle), math.sin(angle)
    sx = (-1 if truth(xf.get("flipH")) else 1) * w / cw
    sy = (-1 if truth(xf.get("flipV")) else 1) * h / ch
    a, b, c, d = cs*sx, sn*sx, -sn*sy, cs*sy
    mx, my = ox+cw/2, oy+ch/2
    return a, b, c, d, x+w/2-a*mx-c*my, y+h/2-b*mx-d*my


def compose(parent, child):
    a,b,c,d,e,f = parent
    u,v,w,z,x,y = child
    return a*u+c*v, b*u+d*v, a*w+c*z, b*w+d*z, a*x+c*y+e, b*x+d*y+f


def point(mat, x, y):
    a,b,c,d,e,f = mat
    return a*x+c*y+e, b*x+d*y+f


def geometry(node):
    xf = node.find("{*}spPr/{*}xfrm")
    return xf if xf is not None else node.find("{*}xfrm")


def invisible_paint(node):
    return node is not None and (node.find("{*}noFill") is not None or
        any(a.get("val") == "0" for a in node.findall("{*}solidFill/*/{*}alpha")))


def text_lines(shape):
    result = []
    for p in shape.findall("{*}txBody/{*}p"):
        runs = []
        for r in p:
            if local(r) == "br":
                runs.append("\n")
            if local(r) in {"r", "fld"} and not invisible_paint(r.find("{*}rPr")):
                runs.append(r.findtext("{*}t") or "")
        result.extend(line.strip() for line in "".join(runs).splitlines() if line.strip())
    return result


def placeholder(node):
    return node.find("{*}nvSpPr/{*}nvPr/{*}ph")


def inherited_geometry(archive, part, shape):
    ph = placeholder(shape)
    if ph is None:
        return None
    for target in ("slideLayout", "slideMaster"):
        part = next((p for kind, p in rels(archive, part).values() if kind == target), None)
        if part is None:
            break
        candidates = ET.fromstring(archive.read(part)).findall("{*}cSld/{*}spTree/{*}sp")
        for candidate in candidates:
            other = placeholder(candidate)
            if other is None:
                continue
            if target == "slideLayout":
                match = other.get("idx", "0") == ph.get("idx", "0")
            else:
                match = other.get("type", "obj") == ph.get("type", "obj")
            if match:
                ph = other
                xf = geometry(candidate)
                if xf is not None:
                    return xf
                break
    return None


@dataclass
class Shape:
    node: object
    id: str
    name: str
    matrix: tuple
    box: tuple
    lines: list

    def matches(self, text):
        l,t,r,b = self.box
        if r<=l or b<=t:
            return False
        words = [*self.lines, "".join(self.lines)]
        return any(norm(w) == norm(text) for w in words)


def slide_shapes(archive, part, width, height):
    root = ET.fromstring(archive.read(part))
    shapes, unknown = [], []
    def walk(tree, parent):
        for node in tree:
            tag = local(node)
            if tag == "AlternateContent":
                # Choose one representation, never combine mutually exclusive branches.
                fallback = node.find("{*}Fallback")
                if fallback is not None:
                    walk(fallback, parent)
                else:
                    unknown.append("AlternateContent without fallback")
                continue
            if tag not in {"sp", "pic", "cxnSp", "grpSp", "graphicFrame"}:
                continue
            nv = node.find("*/{*}cNvPr")
            if nv is None or truth(nv.get("hidden")):
                continue
            name = nv.get("name", nv.get("id", "?"))
            if tag == "grpSp":
                xf = node.find("{*}grpSpPr/{*}xfrm")
                if xf is None:
                    unknown.append(f"{name}: missing group transform")
                else:
                    try:
                        child = compose(parent, transform(xf, group=True))
                    except InputError as error:
                        unknown.append(f"{name}: {error}")
                        continue
                    walk(node, child)
                continue
            xf = geometry(node)
            if xf is None:
                xf = inherited_geometry(archive, part, node)
            if xf is None:
                unknown.append(f"{name}: unresolved shape position")
                continue
            mat = compose(parent, transform(xf))
            corners = [point(mat, x, y) for x, y in ((0,0),(1,0),(0,1),(1,1))]
            xs, ys = zip(*corners)
            box = max(0,min(xs)), max(0,min(ys)), min(1,max(xs)), min(1,max(ys))
            if box[0] > box[2] or box[1] > box[3]:
                continue
            if tag == "graphicFrame":
                data = node.find("{*}graphic/{*}graphicData")
                if data is not None and "diagram" in data.get("uri","").lower():
                    unknown.append(f"{name}: SmartArt needs a separate visual review")
            shapes.append(Shape(node, nv.get("id", ""), name, mat, box, text_lines(node)))
    tree = root.find("{*}cSld/{*}spTree")
    if tree is not None:
        walk(tree, (1/width,0,0,1/height,0,0))
    return root.get("show", "1").lower() not in {"0", "false", "off"}, shapes, unknown


def covers(front, back):
    # A fully opaque rectangular fill can hide all the evidence behind it.
    props = front.node.find("{*}spPr")
    if props is None or abs(front.matrix[1])+abs(front.matrix[2]) > 1e-8:
        return False
    preset = props.find("{*}prstGeom")
    if preset is None or preset.get("prst") != "rect":
        return False
    fill = props.find("{*}solidFill")
    if fill is None or any(a.get("val") != "100000" for a in fill.findall(".//{*}alpha")):
        return False
    l,t,r,b = front.box
    x,y,z,w = back.box
    return l<=x and t<=y and r>=z and b>=w


def word(value, field):
    if not string(value):
        raise InputError(f"{field}: nonempty text required")
    return value.strip()


def positive(value, field):
    if type(value) is not int or value < 1:
        raise InputError(f"{field}: expected a 1-based number")
    return value


def named(value, field):
    text = word(value, field)
    if (not any(c.isalnum() for c in text) or
        re.fullmatch(r"(?:node|step|entity|actor|label|edge|arrow|节点|步骤|实体|标签|对象|箭头|连线|关系)\s*[a-z\d一二三四五六]*", text, re.I)):
        raise InputError(f"{field}: use a paper-specific name or operation instead of {text!r}")
    return text


def center(box):
    return (box[0]+box[2])/2, (box[1]+box[3])/2


def meets(pt, shape, kind):
    x,y = pt
    l,t,r,b = shape.box
    if l-.036 <= x <= r+.036 and t-.048 <= y <= b+.048:
        return True
    return kind == "sequence" and abs(x-(l+r)/2) <= .035 and y >= b-.04


def label_distance(label, start, end):
    x,y = center(label.box)
    dx,dy = end[0]-start[0], end[1]-start[1]
    length = dx*dx + dy*dy
    if length < 1e-8:
        return math.inf
    along = ((x-start[0])*dx + (y-start[1])*dy)/length
    if not -.13 <= along <= 1.13:
        return math.inf
    return math.hypot(x-start[0]-along*dx, y-start[1]-along*dy)


def arrow(shape):
    n = shape.node
    geom = n.find("{*}spPr/{*}prstGeom")
    preset = geom.get("prst") if geom is not None else ""
    blocks = {"leftArrow":((1,.5),(0,.5)), "rightArrow":((0,.5),(1,.5)),
              "upArrow":((.5,1),(.5,0)), "downArrow":((.5,0),(.5,1)),
              "leftRightArrow":((0,.5),(1,.5)), "upDownArrow":((.5,0),(.5,1))}
    if preset in blocks and local(n) == "sp":
        props, line = n.find("{*}spPr"), n.find("{*}spPr/{*}ln")
        if invisible_paint(props) and invisible_paint(line):
            return None
        a,b = blocks[preset]
        return point(shape.matrix,*a), point(shape.matrix,*b), None, None, preset in {"leftRightArrow","upDownArrow"}, True
    if local(n) != "cxnSp" and preset not in {"line", "straightConnector1", "lineInv"}:
        return None
    line = n.find("{*}spPr/{*}ln")
    if invisible_paint(line) or (line is not None and line.get("w") == "0"):
        return None
    a,b = ((0,1),(1,0)) if preset == "lineInv" else ((0,0),(1,1))
    p,q = point(shape.matrix,*a),point(shape.matrix,*b)
    if math.dist(p,q) < 1e-6:
        return None
    start, end = n.find("*/{*}cNvCxnSpPr/{*}stCxn"), n.find("*/{*}cNvCxnSpPr/{*}endCxn")
    s = start.get("id") if start is not None else None
    e = end.get("id") if end is not None else None
    head = n.find("{*}spPr/{*}ln/{*}headEnd")
    tail = n.find("{*}spPr/{*}ln/{*}tailEnd")
    h = head is not None and head.get("type", "none") != "none"
    t = tail is not None and tail.get("type", "none") != "none"
    if h and not t:
        p,q,s,e = q,p,e,s
    return p,q,s,e,h and t,h or t


def edge_distance(shape, orientation, sources, targets, captions, kind):
    start, end, start_id, end_id = orientation
    sources = [a for a in sources if start_id == a.id or meets(start, a, kind)]
    targets = [b for b in targets if end_id == b.id or meets(end, b, kind)]
    distances = []
    for a in sources:
        for b in targets:
            if len({a.id, b.id, shape.id}) != 3:
                continue
            for caption in captions:
                if caption.id not in (a.id, b.id):
                    distances.append(0 if caption.id == shape.id else label_distance(caption, start, end))
    return min(distances, default=math.inf)


def diagram(spec, shapes):
    kind = spec.get("kind")
    if kind not in ("flow","sequence","graph"):
        raise InputError("diagram.kind: expected flow, sequence or graph")
    names = [named(e,"entity") for e in array(spec.get("entities"),"entities")]
    if len(names) < 2 or len({norm(n) for n in names}) != len(names):
        raise InputError("diagram needs at least two distinct named entities")
    nodes = {}
    for name in names:
        nodes[name] = [s for s in shapes if s.matches(name)]
        if not nodes[name]:
            return False, f"entity {name!r} absent as editable, visible text"
    edges = array(spec.get("edges"), "edges")
    if not edges:
        raise InputError("diagram needs a labeled relationship")
    arrows = [(s, a) for s in shapes if (a := arrow(s))]
    matched = []
    used = set()
    for edge in edges:
        edge = obj(edge,"edge")
        source, target = word(edge.get("from"),"from"), word(edge.get("to"),"to")
        if source == target or source not in nodes or target not in nodes:
            raise InputError(f"invalid edge endpoints {source!r}, {target!r}")
        label = named(edge.get("label"),"edge.label")
        if norm(label) in {norm(source), norm(target)}:
            raise InputError("edge.label must identify the relation, action, value or data carried")
        captions = [s for s in shapes if s.matches(label)]
        witness = None
        best = math.inf
        for shape, (p, q, src, dst, both, directed) in arrows:
            if shape.id in used or (kind != "graph" and not directed):
                continue
            orientations = [(p, q, src, dst)]
            if both or kind == "graph":
                orientations.append((q, p, dst, src))
            distance = min(edge_distance(shape, orientation, nodes[source], nodes[target], captions, kind)
                           for orientation in orientations)
            if distance <= .095 and distance < best:
                best, witness = distance, shape
        if witness is None:
            return False, f"{source} → {target} ({label}): no matching editable {'line' if kind == 'graph' else 'arrow in this direction'} with an adjacent visible label"
        used.add(witness.id)
        symbol = "—" if kind == "graph" else "→"
        matched.append(f"{source} {symbol} {target}: {label} [{witness.name} #{witness.id}]")
    return True, matched


def comparison(spec, shapes):
    rows = [array(r, "comparison row") for r in array(spec.get("rows"), "comparison.rows")]
    if len(rows) < 2 or len(rows[0]) < 2 or any(len(row) != len(rows[0]) for row in rows):
        raise InputError("comparison.rows needs a rectangular grid with at least two rows and two columns")
    rows = [[norm(word(v, "cell text")) for v in row] for row in rows]
    if len({tuple(row) for row in rows}) < 2 or len(set(zip(*rows))) < 2:
        raise InputError("comparison.rows needs distinct rows and columns")
    for shape in shapes:
        table = shape.node.find(".//{*}tbl")
        if table is None:
            continue
        if not all(0 <= xy <= 1 for corner in ((0,0),(0,1),(1,0),(1,1)) for xy in point(shape.matrix,*corner)):
            continue
        grid = [[norm("".join(text_lines(cell))) for cell in row.findall("{*}tc")] for row in table.findall("{*}tr")]
        for top in range(len(grid) - len(rows) + 1):
            for left in range(len(grid[top]) - len(rows[0]) + 1):
                if all(grid[top+i][left:left+len(row)] == row for i, row in enumerate(rows)):
                    return True, {"table": shape.name, "rows": len(rows), "columns": len(rows[0])}
    # Editable text arranged as a matrix: each cell must be a different visible shape.
    grid = []
    seen = set()
    for row in rows:
        cells = []
        for value in row:
            matches = [s for s in shapes if s.matches(value)]
            if len(matches) != 1 or matches[0].id in seen:
                return False, f"comparison cell absent or ambiguous: {value}; use a native table for repeated cell text"
            seen.add(matches[0].id)
            cells.append(matches[0].box)
        grid.append(cells)
    for row in grid:
        if max(b[1] for b in row) >= min(b[3] for b in row) or any(a[2] > b[0]+.005 for a,b in zip(row,row[1:])):
            return False, "comparison row: cells must share a reading line and run left to right"
    for col in zip(*grid):
        if max(b[0] for b in col) >= min(b[2] for b in col) or any(a[3] > b[1]+.005 for a,b in zip(col,col[1:])):
            return False, "comparison column: rows are reversed, overlap or have no common alignment"
    return True, {"rows": len(rows), "columns": len(rows[0])}


def chart_series(spec, shapes, archive, part):
    name = word(spec.get("series"), "chart.series")
    points = array(spec.get("points"), "chart.points")
    if len(points) < 2 or any(not isinstance(p,list) or len(p)!=2 for p in points):
        raise InputError("chart.points needs at least two [category, value] pairs from the same series")
    expected = [(norm(word(p[0],"chart category")), word(p[1],"chart value")) for p in points]
    if len({key for key,_ in expected}) != len(points):
        raise InputError("chart.points needs distinct categories")
    related = rels(archive,part)
    def values(series, path):
        return {pt.get("idx"): pt.findtext("{*}v","") for pt in series.findall(path+"/.//{*}pt")}
    for shape in shapes:
        ref = shape.node.find("{*}graphic/{*}graphicData/{*}chart")
        if ref is None or (shape.box[2]-shape.box[0])*(shape.box[3]-shape.box[1]) < .03:
            continue
        target = related.get(attr(ref,"id"))
        if not target or target[0] != "chart":
            continue
        for series in ET.fromstring(archive.read(target[1])).findall(".//{*}ser"):
            if not any(norm(v.text or "") == norm(name) for v in series.findall("{*}tx/.//{*}v")):
                continue
            cats = values(series,"{*}cat") or values(series,"{*}xVal")
            vals = values(series,"{*}val") or values(series,"{*}yVal")
            pairs = {(norm(category), vals[i]) for i,category in cats.items() if i in vals}
            if all(pair in pairs for pair in expected):
                return True, {"chart":shape.name,"series":name,"points":expected}
    return False, f"no displayed native chart matches series {name!r} and its category/value pairs"


def citation_present(shapes, spec):
    def canonical(text):
        return re.sub(r"(?:figure|fig\.?|图)[.．]?(?=\d)", "图", norm(text))
    quote = canonical(word(spec.get("source_label",spec["reference"]),"source_label"))
    return any(re.search(re.escape(quote) + (r"(?!\d)" if quote[-1].isdigit() else ""), canonical(line))
               for s in shapes for line in s.lines)


def source_file(base, spec, key):
    path = (base / word(spec.get(key),key)).resolve()
    sha = word(spec.get(key+"_sha256"),key+"_sha256").lower()
    if not re.fullmatch("[0-9a-f]{64}",sha):
        raise InputError(f"{key}_sha256 needs the 64 hexadecimal digits from the reviewed file")
    if not path.is_file():
        raise InputError(f"reviewed {key} unavailable: {path}")
    return path, sha, digest(path)


def figure(spec, base, archive, part, shapes, diagrams_ok):
    kind = spec.get("kind")
    if kind not in ("original","redraw"):
        raise InputError("figure.kind: expected original or redraw")
    page = positive(spec.get("page"),"PDF page")
    reference = word(spec.get("reference"),"figure or source reference")
    pdf, expected, actual = source_file(base, spec, "pdf")
    if expected != actual:
        return "failed", f"{pdf.name}: PDF SHA256 differs from the reviewed source"
    with pdf.open("rb") as source:
        if b"%PDF-" not in source.read(1024):
            raise InputError(f"{pdf.name} does not contain a PDF header")
    ref = f"{pdf.name}, p.{page}, {reference} [sha256 {actual}]"
    if kind == "redraw":
        reason = word(spec.get("reason"),"reason for source-grounded redraw")
        if not diagrams_ok:
            return "failed", f"{ref}: redraw needs a verified editable diagram on the same slide"
        if not citation_present(shapes,spec):
            return "unassessed",f"{ref}: source citation was not located in visible editable text"
        return "passed", {"source":ref,"author_reason":reason,"kind":"redraw"}
    crop, expected, actual = source_file(base,spec,"crop")
    if expected != actual:
        return "failed", f"{crop.name}: crop SHA256 differs from the reviewed file"
    min_area = spec.get("min_area_fraction", .03)
    if type(min_area) not in (int,float) or not 0 < min_area <= 1:
        raise InputError("min_area_fraction must be greater than 0 and at most 1")
    with crop.open("rb") as source:
        header = source.read(24)
    if header.startswith(b"\x89PNG\r\n\x1a\n") and len(header) == 24:
        w,h = struct.unpack(">II",header[16:24])
        if w*h < 4096 or min(w,h) < 16:
            return "unassessed",f"{crop.name}: {w}×{h} pixels; confirm that the source labels can be read"
    related = rels(archive,part)
    found = []
    images = []
    for shape in shapes:
        fill = shape.node.find("{*}blipFill")
        if local(shape.node) == "sp":
            # Rectangular picture fills can preserve the same source bytes as a picture.
            preset = shape.node.find("{*}spPr/{*}prstGeom")
            if preset is not None and preset.get("prst") == "rect":
                fill = shape.node.find("{*}spPr/{*}blipFill")
        if fill is None:
            continue
        blip = fill.find("{*}blip")
        if blip is None or any(a.get("amt") == "0" for a in blip.findall("{*}alphaModFix")):
            continue
        # Modern PowerPoint displays the SVG when an SVG and raster fallback coexist.
        svg = blip.find(".//{*}svgBlip")
        refid = attr(svg if svg is not None else blip, "embed")
        rel = related.get(refid)
        if not rel or rel[0] != "image":
            continue
        image = rel[1]
        images.append(image)
        if hashlib.sha256(archive.read(image)).hexdigest() != expected:
            continue
        if fill.find("{*}tile") is not None:
            found.append(f"{shape.name}: paper image is tiled")
            continue
        rect = fill.find("{*}srcRect")
        if rect is not None and any(int(rect.get(k,"0")) != 0 for k in "ltrb"):
            found.append(f"{shape.name}: slide crops the verified image again")
            continue
        x,y,r,b = shape.box
        area = min((r-x)*(b-y), abs(shape.matrix[0]*shape.matrix[3]-shape.matrix[1]*shape.matrix[2]))
        if area + 1e-9 < min_area or r-x < .10 or b-y < .085:
            found.append(f"{shape.name}: projected area {area:.1%} (required {min_area:.1%}), width {r-x:.1%}, height {b-y:.1%}")
            continue
        if any(not -.005<=v<=1.005 for pair in ((0,0),(1,0),(0,1),(1,1)) for v in point(shape.matrix,*pair)):
            found.append(f"{shape.name}: projected picture is partly off slide")
            continue
        if not citation_present(shapes,spec):
            return "unassessed",f"{ref}: picture bytes match but its source citation was not located in visible editable text"
        return "passed", {"source":ref,"crop_sha256":expected,"media":image,"shape":shape.name,"visible_area_fraction":round(area,4)}
    detail = "; ".join(found) if found else f"no displayed picture matches reviewed crop {crop.name} ({expected}); slide images: {images}"
    return "failed", detail


def experiment_flow(spec, shapes):
    """Locate the visible method, axis labels, readout and conclusion in reading order."""
    def locate(value, key):
        text = word(value, f"experiment.{key}")
        matches = [s.box[1] for s in shapes if s.matches(text)]
        if len(matches) != 1:
            raise InputError(f"experiment.{key}: expected one visible match for {text!r}, found {len(matches)}")
        return matches[0]

    method = locate(spec.get("method"), "method")
    labels = spec.get("axes")
    labels = [labels] if isinstance(labels, str) else array(labels, "experiment.axes")
    if not labels:
        raise InputError("experiment.axes: expected at least one visible axis annotation")
    axes = [locate(value, "axes") for value in labels]
    readout = locate(spec.get("readout"), "readout")
    conclusion = locate(spec.get("conclusion"), "conclusion")
    if not method < min(axes) <= max(axes) < readout < conclusion:
        raise InputError("experiment: expected top-down order method → axes → readout → conclusion")
    return ["method", "axes", "readout", "conclusion"]


def verify(manifest_path, pptx_path):
    """Return a JSON-compatible receipt; missing input or unsupported evidence is unassessed."""
    manifest_path, pptx_path = Path(manifest_path), Path(pptx_path)
    checks, errors, hashes = [], [], {}
    def record(page, check, status, detail):
        checks.append(dict(slide=page, check=check, status=status, detail=detail))
        if status != "passed":
            errors.append(f"slide {page} {check} [{status}]: {detail}")
    try:
        for path in (manifest_path,pptx_path):
            hashes[str(path.resolve())] = digest(path)
        pages = array(obj(read(manifest_path), "manifest").get("pages"),"pages")
        if not pages:
            raise InputError("manifest lists no slide witnesses")
        with ZipFile(pptx_path) as archive:
            part = next((p for k,p in rels(archive,"").values() if k == "officeDocument"),"ppt/presentation.xml")
            pres = ET.fromstring(archive.read(part))
            size = pres.find("{*}sldSz")
            if size is None:
                raise InputError("presentation has no slide size")
            width, height = float(size.attrib["cx"]), float(size.attrib["cy"])
            if min(width,height) <= 0:
                raise InputError("empty slide size")
            related = rels(archive,part)
            slide_parts = []
            for slide in pres.findall("{*}sldIdLst/{*}sldId"):
                rid = next((v for k,v in slide.attrib.items() if k.endswith("}id")),None)
                slide_parts.append(related[rid][1])
            seen = set()
            for page in pages:
                page = obj(page,"page")
                number = positive(page.get("slide"),"slide")
                if number in seen:
                    raise InputError(f"duplicate manifest entry for slide {number}")
                seen.add(number)
                title = word(page.get("title"),"title")
                if number > len(slide_parts):
                    record(number,"slide","failed",f"deck has {len(slide_parts)} slides")
                    continue
                part = slide_parts[number-1]
                shown, all_shapes, unknown = slide_shapes(archive,part,width,height)
                if not shown:
                    record(number,"slide","failed","requested slide is hidden")
                    continue
                shapes = [s for i,s in enumerate(all_shapes) if not any(covers(f,s) for f in all_shapes[i+1:])]
                def text_check(check, wanted, candidates):
                    matches = [s.name for s in candidates if s.matches(wanted)]
                    status = "passed" if matches else ("unassessed" if unknown else "failed")
                    record(number,check,status,matches or f"{wanted!r} absent at the requested location; unresolved: {unknown}")
                titles = [s for s in shapes if (ph := placeholder(s.node)) is not None and ph.get("type") in ("title","ctrTitle")]
                text_check("title",title,titles or shapes)
                if "stage" in page:
                    stage = obj(page["stage"],"stage")
                    position = stage.get("position")
                    if position not in (None,"top_right"):
                        raise InputError(f"unknown stage position {position!r}")
                    candidates = [s for s in shapes if not s.matches(title)]
                    if position:
                        candidates = [s for s in candidates if center(s.box)[0] >= .66 and s.box[0]>=.50 and center(s.box)[1]<=.25 and s.box[3]<=.34]
                    text_check("stage" if not position else "stage.top_right",word(stage.get("text"),"stage.text"),candidates)
                diagrams = array(page.get("diagrams",[]),"diagrams")
                figures = array(page.get("figures",[]),"figures")
                comparisons = array(page.get("comparisons",[]),"comparisons")
                charts = array(page.get("charts",[]),"charts")
                if not any((diagrams,figures,comparisons,charts)) and not {"stage","experiment"} & page.keys():
                    raise InputError(f"slide {number}: no stage, figure or diagram to check")
                if "experiment" in page:
                    try:
                        detail = experiment_flow(obj(page["experiment"], "experiment"), shapes)
                        record(number, "experiment", "passed", detail)
                    except InputError as error:
                        record(number, "experiment", "failed", str(error))
                diagrams_ok = bool(diagrams)
                for item in diagrams:
                    try:
                        ok, detail = diagram(obj(item,"diagram"),shapes)
                        status = "passed" if ok else ("unassessed" if unknown else "failed")
                    except InputError as error:
                        ok, status, detail = False, "unassessed", str(error)
                    diagrams_ok &= ok
                    record(number,"diagram",status,detail)
                for item in comparisons:
                    ok, detail = comparison(obj(item,"comparison"),shapes)
                    record(number,"comparison","passed" if ok else "failed",detail)
                for item in charts:
                    ok, detail = chart_series(obj(item,"chart"),shapes,archive,part)
                    record(number,"chart","passed" if ok else "failed",detail)
                for item in figures:
                    try:
                        status, detail = figure(obj(item,"figure"),manifest_path.parent,archive,part,shapes,diagrams_ok)
                        if status == "failed" and unknown and isinstance(detail,str) and detail.startswith("no displayed picture"):
                            status,detail = "unassessed",f"{detail}; unresolved shapes: {unknown}"
                    except (OSError, InputError) as error:
                        status,detail = "unassessed",str(error)
                    record(number,"figure",status,detail)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, ET.ParseError) as error:
        record(None,"input","unassessed",str(error))
    states = {c["status"] for c in checks}
    status = "failed" if "failed" in states else "unassessed" if "unassessed" in states else "passed"
    return {"status":status,"passed":status=="passed","checks":checks,"errors":errors,"hashes":hashes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog="See the module docstring for a sample manifest and exit codes.")
    for key in ("manifest","pptx","receipt"):
        parser.add_argument("--"+key,required=True,type=Path)
    args = parser.parse_args(argv)
    protected = {args.manifest.resolve(),args.pptx.resolve(),Path(__file__).resolve(),Path(__file__).with_name("transition_screen.py").resolve()}
    try:
        data = read(args.manifest)
        for row in data.get("pages",[]):
            for fig in row.get("figures",[]):
                protected.update((args.manifest.parent / fig[k]).resolve() for k in ("pdf","crop") if string(fig.get(k)))
    except (OSError, ValueError, AttributeError, TypeError):
        pass  # verify() reports malformed input in the receipt.
    if args.receipt.resolve() in protected:
        parser.error("receipt cannot overwrite source evidence or implementation")
    result = verify(args.manifest,args.pptx)
    save(args.receipt,result)
    print("figure_evidence", result["status"], *result["errors"], sep="\n")
    return {"passed":0,"failed":1,"unassessed":2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
