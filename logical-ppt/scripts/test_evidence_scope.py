from unittest import TestCase, main
from checks.evidence_scope import audit_screen


class EvidenceScopeTests(TestCase):
    def test_instance_cannot_discharge_population_question(self):
        pages={"a":["需要验证等待时间的总体分布。"],"b":["看一条请求的运行记录。"],"c":["由此推导等待时间的分布。"]}
        self.assertEqual([(r["from"],r["to"]) for r in audit_screen(pages)],[("a","b")])
        pages["b"].append("这一例只说明怎样记录到达时间，下一页再推导等待时间的分布。")
        self.assertEqual(audit_screen(pages),[])
        del pages["c"]
        self.assertTrue(audit_screen(pages))

    def test_counterexample_and_nonstatistical_example(self):
        self.assertFalse(audit_screen({"a":["怎样验证所有输入都正确？寻找反例。"],"b":["一个算例就是反例。"]}))
        self.assertFalse(audit_screen({"a":["怎样读取一条请求？"],"b":["一个算例说明读法。"]}))


if __name__=="__main__":
    main()
