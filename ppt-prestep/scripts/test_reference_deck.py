"""Exercise the optional PPTX input path and detect a visually incorrect component."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

@unittest.skipUnless(importlib.util.find_spec('pptx') and importlib.util.find_spec('docx'),
                     'PPTX production extras are not installed')
class ReferenceDeckTests(unittest.TestCase):
    def test_editable_table_source_binding_and_position_control(self):
        from pptx import Presentation
        from reference_deck import LIBRARY, compose, verify, write_speech
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = root / 'source.pptx'
            sample = Presentation()
            slide = sample.slides.add_slide(sample.slide_layouts[6])
            heading = slide.shapes.add_textbox(8000, 8000, 800000, 250000)
            heading.text = '方法如何比较'
            sample.save(src)
            table = [['路线','做法','范围'],['甲','先读','单次'],['乙','并行','多次'],['丙','缓存','有界']]
            plan = {'budget':9,'pages':[{'layout':13,'seconds':9,'notes':'先明确比较条件。',
                    'slots':{'11':'第二部分','2':{'page':1,'shape':heading.shape_id},
                             '13':'原文表一','22':table,'24':'在同一条件下比较。'}}]}
            layout = root / 'layout.json'
            layout.write_text(json.dumps(plan), encoding='utf8')
            output = root / 'out.pptx'
            doc = root / 'notes.docx'
            compose(src,layout,output)
            write_speech(output,plan,doc)
            self.assertTrue(verify(src,layout,output,doc)['passed'])
            deck = Presentation(output)
            self.assertEqual(len(deck.slides[0].shapes),len(Presentation(LIBRARY).slides[2].shapes))
            self.assertIn(heading.text,[s.text for s in deck.slides[0].shapes if s.has_text_frame])
            actual = next(s for s in deck.slides[0].shapes if s.has_table)
            self.assertEqual(actual.table.cell(3,2).text,'有界')
            actual.left += 914400
            deck.save(output)
            self.assertFalse(verify(src,layout,output,doc)['passed'])
            del plan['pages'][0]['slots']['22']
            layout.write_text(json.dumps(plan), encoding='utf8')
            with self.assertRaisesRegex(ValueError,'missing slots'):
                compose(src,layout,output)

if __name__ == '__main__':
    unittest.main()
