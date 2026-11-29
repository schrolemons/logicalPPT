"""Inspect a content PPTX and compose its new slides using the part-II component library."""
import argparse
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

LIBRARY = Path(__file__).resolve().parents[1] / 'assets' / 'paper-section.pptx'


def inventory(shapes):
    result = {}
    for shape in shapes:
        box = [round(n / 914400, 3) for n in (shape.left, shape.top, shape.width, shape.height)]
        item = {'name': shape.name, 'box_inches': box}
        if shape.has_table:
            item['table'] = [[cell.text for cell in row.cells] for row in shape.table.rows]
        elif shape.has_text_frame:
            item['text'] = shape.text
        elif shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            item['children'] = inventory(shape.shapes)
        elif shape.has_chart:
            item['series'] = [{'name': s.name, 'values': list(s.values)} for s in shape.chart.series]
        elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            item['picture'] = shape.image.ext
        result[str(shape.shape_id)] = item
    return result


def inspect(path):
    rows = []
    for n, slide in enumerate(Presentation(path).slides, 1):
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        rows.append({'page': n, 'shapes': inventory(slide.shapes), 'notes': notes.text if notes else ''})
    return rows


def set_text(frame, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Text slots require nonempty strings')
    # Preserve the first paragraph and run style, including East Asian fonts.
    first = frame.paragraphs[0]
    exemplar = deepcopy(first._p)
    frame.clear()
    body = frame._txBody
    body.remove(body.p_lst[0])
    for line in value.splitlines():
        par = deepcopy(exemplar)
        for child in list(par):
            if child.tag not in (qn('a:pPr'), qn('a:endParaRPr')):
                par.remove(child)
        run = par.add_r()
        props = exemplar.find('./' + qn('a:r') + '/' + qn('a:rPr'))
        if props is not None:
            run.insert(0, deepcopy(props))
        run.text = line
        body.append(par)


def picture_bytes(value, source, folder):
    if isinstance(value, dict):
        shape = source_shape(source, value)
        return shape.image.blob
    return (folder / value).read_bytes()


def source_shape(source, ref):
    page = ref['page']
    if type(page) is not int or not 1 <= page <= len(source.slides):
        raise ValueError(f'Invalid input slide {page}')
    shapes = source.slides[page - 1].shapes
    for key in str(ref['shape']).split('/'):
        shape = next((s for s in shapes if str(s.shape_id) == key), None)
        if shape is None:
            raise ValueError(f'Input slide {page} has no shape {key}')
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            shapes = shape.shapes
    return shape


def compose(input_pptx, plan_file, out, library=LIBRARY):
    if out.resolve() in {p.resolve() for p in (input_pptx, plan_file, library)}:
        raise ValueError('Choose a separate output file')
    source, templates, result = Presentation(input_pptx), Presentation(library), Presentation()
    result.slide_width, result.slide_height = templates.slide_width, templates.slide_height
    plan = json.loads(plan_file.read_text(encoding='utf8'))
    if not plan['pages'] or not all(type(p['seconds']) is int and p['seconds'] > 0 for p in plan['pages']):
        raise ValueError('Each slide needs a positive integer rehearsal budget')
    if sum(p['seconds'] for p in plan['pages']) != plan['budget']:
        raise ValueError('Slide budgets do not add up to the requested duration')
    for n, page in enumerate(plan['pages'], 1):
        idx = page['layout']
        if type(idx) is not int or not 11 <= idx < 11 + len(templates.slides):
            raise ValueError(f'Unknown layout {idx}')
        template = templates.slides[idx - 11]
        vals = page['slots']
        needed = {str(sh.shape_id) for sh in template.shapes if sh.name.startswith('slot.')}
        if set(vals) != needed:
            raise ValueError(f'Page {n}, missing slots {needed-set(vals)}, unknown slots {set(vals)-needed}')
        slide = result.slides.add_slide(result.slide_layouts[6])
        bg = template._element.cSld.bg
        if bg is not None:
            slide._element.cSld.insert(0, deepcopy(bg))
        for sh in template.shapes:
            key = str(sh.shape_id)
            element = deepcopy(sh._element)
            slide.shapes._spTree.insert_element_before(element, 'p:extLst')
            dest = slide.shapes[-1]
            if sh.name == 'page.number':
                set_text(dest.text_frame, f'{n:02}')
            if key not in vals:
                continue
            val = vals[key]
            if dest.shape_type == MSO_SHAPE_TYPE.PICTURE:
                blob = picture_bytes(val, source, plan_file.parent)
                part, rid = slide.part.get_or_add_image_part(BytesIO(blob))
                # Contain the image in its reference panel, preserving aspect ratio.
                w, h = part.image.size
                ow, oh = dest.width, dest.height
                scale = min(ow / w, oh / h)
                dest.left += (ow - int(w * scale)) // 2
                dest.top += (oh - int(h * scale)) // 2
                dest.width, dest.height = int(w * scale), int(h * scale)
                dest._element.blipFill.blip.rEmbed = rid
            elif dest.has_table:
                table = dest.table
                if len(val) != len(table.rows) or any(len(row) != len(table.columns) for row in val):
                    raise ValueError(f'Page {n}, table {key}: reference dimensions required')
                for i, row in enumerate(val):
                    for j, text in enumerate(row):
                        set_text(table.cell(i, j).text_frame, text)
            else:
                if isinstance(val, dict):
                    val = source_shape(source, val).text
                set_text(dest.text_frame, val)
        notes = page['notes']
        if not isinstance(notes, str) or not notes.strip():
            raise ValueError(f'Page {n} needs speaker notes')
        slide.notes_slide.notes_text_frame.text = notes
    with NamedTemporaryFile(dir=out.parent, suffix='.pptx', delete=False) as temp:
        temp_path = Path(temp.name)
    try:
        result.save(temp_path)
        temp_path.replace(out)
    finally:
        temp_path.unlink(missing_ok=True)


def write_speech(pptx, plan, out):
    from docx import Document
    from docx.shared import Pt
    from docx.oxml.ns import qn as word_name

    doc = Document()
    normal = doc.styles['Normal']
    normal.font.name = 'Microsoft YaHei'
    normal.font.size = Pt(12)
    normal._element.get_or_add_rPr().rFonts.set(word_name('w:eastAsia'), 'Microsoft YaHei')
    doc.add_heading(f"逐页口播 · {plan['budget']}秒", 0)
    elapsed = 0
    for n, (slide, page) in enumerate(zip(Presentation(pptx).slides, plan['pages']), 1):
        title = next(s.text for s in slide.shapes if s.name == 'slot.页标题')
        end = elapsed + page['seconds']
        doc.add_heading(f'{n:02}　{title}', 1)
        doc.add_paragraph(f'{elapsed//60}:{elapsed%60:02}–{end//60}:{end%60:02}　｜　{page["seconds"]}秒')
        doc.add_paragraph(slide.notes_slide.notes_text_frame.text)
        elapsed = end
    doc.save(out)


def verify(input_pptx, plan_file, pptx, docx=None):
    plan = json.loads(plan_file.read_text(encoding='utf8'))
    with TemporaryDirectory() as folder:
        expected_path = Path(folder) / 'expected.pptx'
        compose(input_pptx, plan_file, expected_path)
        expected = Presentation(expected_path)
    actual = Presentation(pptx)
    errors = []
    if (expected.slide_width, expected.slide_height) != (actual.slide_width, actual.slide_height):
        errors.append('画布尺寸不一致')
    if len(actual.slides) != len(expected.slides):
        errors.append('放映页数不一致')
    for n, (want, found) in enumerate(zip(expected.slides, actual.slides), 1):
        if len(want.shapes) != len(found.shapes):
            errors.append(f'第{n}页组件数量不一致')
        for a, b in zip(want.shapes, found.shapes):
            # Compare shape type, geometry, text, tables, fills and stacking order.
            # Image relationship IDs may legitimately change on repackaging.
            def normalized(shape):
                node = deepcopy(shape._element)
                for blip in node.xpath('.//a:blip'):
                    blip.attrib.pop(qn('r:embed'), None)
                return node.xml
            if normalized(a) != normalized(b):
                errors.append(f'第{n}页 {a.name} 的内容或结构不一致')
            elif a.shape_type == MSO_SHAPE_TYPE.PICTURE and a.image.blob != b.image.blob:
                errors.append(f'第{n}页 {a.name} 图片不一致')
        notes = found.notes_slide.notes_text_frame if found.has_notes_slide else None
        if notes is None or notes.text != plan['pages'][n-1]['notes']:
            errors.append(f'第{n}页备注不一致')
    if docx:
        with ZipFile(docx) as z:
            xml = ElementTree.fromstring(z.read('word/document.xml'))
        paragraphs = [''.join(x.text or '' for x in p.findall('.//{*}t')) for p in xml.findall('.//{*}p')]
        ordered = []
        elapsed = 0
        for n, (slide, page) in enumerate(zip(expected.slides, plan['pages']), 1):
            title = next(s.text for s in slide.shapes if s.name == 'slot.页标题')
            end = elapsed + page['seconds']
            ordered.extend([f'{n:02}　{title}', f'{elapsed//60}:{elapsed%60:02}–{end//60}:{end%60:02}　｜　{page["seconds"]}秒', page['notes']])
            elapsed = end
        if paragraphs[1:] != ordered:
            errors.append('DOCX页序、用时或正文与底稿不一致')
    return {'passed': not errors, 'budget':plan['budget'], 'pages':len(actual.slides),
            'layouts':[p['layout'] for p in plan['pages']], 'errors':errors}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    scan = sub.add_parser('inspect')
    scan.add_argument('input', type=Path)
    sub.add_parser('layouts')
    make = sub.add_parser('render')
    check = sub.add_parser('check')
    for command in (make, check):
        for key in ('input', 'plan', 'output'):
            command.add_argument(key, type=Path)
        command.add_argument('--docx', type=Path)
    check.add_argument('--receipt', type=Path)
    args = cli.parse_args()
    if args.command == 'render':
        if args.docx and args.docx.resolve() in {p.resolve() for p in (args.input, args.plan, args.output, LIBRARY)}:
            cli.error('Choose a separate DOCX output')
        compose(args.input, args.plan, args.output)
        if args.docx:
            write_speech(args.output, json.loads(args.plan.read_text(encoding='utf8')), args.docx)
    elif args.command == 'check':
        report = verify(args.input, args.plan, args.output, args.docx)
        data = json.dumps(report, ensure_ascii=False, indent=2)
        if args.receipt:
            protected = [args.input, args.plan, args.output, LIBRARY]
            if args.docx:
                protected.append(args.docx)
            if args.receipt.resolve() in {p.resolve() for p in protected}:
                cli.error('Choose a separate receipt file')
            args.receipt.write_text(data + '\n', encoding='utf8')
        print(data)
        raise SystemExit(0 if report['passed'] else 1)
    else:
        rows = inspect(LIBRARY if args.command == 'layouts' else args.input)
        if args.command == 'layouts':
            for row in rows:
                row['layout'] = row.pop('page') + 10
                row['shapes'] = {k:v for k,v in row['shapes'].items() if v['name'].startswith('slot.')}
        print(json.dumps(rows, ensure_ascii=False, indent=2))
