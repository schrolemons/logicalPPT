import unittest
from copy import deepcopy
from naming_scope import verify


def sample():
    label = "时钟校正器（CLK）"
    text = "时钟校正器根据采样时刻校正偏差"
    page = {"id":"a","title":text,"script":"CLK校正采样偏差。",
            "blocks":[{"anchor":label},{"anchor":text,"uses":["clock"]}]}
    return {"content_graph":{"mode":"full","pages":{"a":{"role":"content"}}},
            "pages":[page],"terms":{"clock":{"name":"时钟校正器","aliases":["CLK"]},
                                    "tag":{"name":"采样时刻"}},
            "sentence_design":{"patterns":[["a","b1","action","时钟校正器","根据","采样时刻"]]},
            "audience_map":{"components":[{"name":"时钟校正器"}]}}, {"a":[label,text]}


class ScopeTest(unittest.TestCase):
    def test_variants(self):
        p, display = sample()
        self.assertEqual(verify(p, display), [])
        q = deepcopy(p)
        q["audience_map"]["components"][0]["name"]="控制板"
        self.assertIn("NAMES_COMPONENT","".join(verify(q,display)))
        self.assertIn("NAMES_ALIAS","".join(verify(p,{"a":display["a"][1:]})))
        q = deepcopy(p)
        q["pages"][0]["script"]+="滤波器随即更新。"
        q["terms"]["extra"]={"name":"滤波器"}
        self.assertIn("NAMES_SCOPE","".join(verify(q,display)))
        q["pages"][0]["blocks"][1]["uses"].append("extra")
        self.assertEqual(verify(q,display),[])
        q["terms"]["extra"]["aliases"]=["CLK"]
        self.assertIn("NAMES_AMBIGUOUS","".join(verify(q,display)))

    def test_short_form_inside_full_word_and_ordinary_language(self):
        p,d=sample()
        p["terms"]["clock"]["aliases"] = ["校正器","CLK"]
        p["pages"][0]["script"] = "因此时钟校正器就能完成校正。CLKX是另一段文字。"
        self.assertEqual(verify(p,d),[])


if __name__=="__main__":
    unittest.main()
