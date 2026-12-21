import json
import unittest
from report_workbench.core.weekly import build_payload, iso_week_dates, FLOW, FORM, CHILD


def sample():
    row = {"周报_日期":"2026-12-21","周报_项目名称":"旧项目",
           "周报_项目编码":"P1","周报_工作内容":"旧内容"}
    return {"url":"https://bee.ai-paas.com/SystemFrameWorkV3/Ajax/Task/LoadService.aspx?TaskGuid=test&FormEvent=0",
            "data":{FLOW:json.dumps({"WorkFlowType":"项目周报","WorkFlowInstanceID":0}),
                    FORM:json.dumps({"流程主表":{"主表_年份":"2026","主表_周":"52"},"old":row}),
                    CHILD:json.dumps({"明细":{"old":row}})}}


class WeeklyTest(unittest.TestCase):
    def test_year_boundary(self):
        self.assertEqual(iso_week_dates("2026-W01")[0].isoformat(),"2025-12-29")
        with self.assertRaises(ValueError):
            iso_week_dates("2026-W99")

    def test_payload(self):
        data = build_payload(sample(),"2026-W01",[{"date":"2025-12-29","project":"项目A","code":"A","content":"开发"}])
        form = json.loads(data[FORM])
        children = json.loads(data[CHILD])["明细"]
        self.assertEqual(form["流程主表"]["主表_周"],"1")
        self.assertNotIn("old",form)
        key, row = next(iter(children.items()))
        self.assertEqual(form[key],row)
        self.assertEqual(row["周报_工作内容"],"开发")

    def test_outside_week(self):
        with self.assertRaises(ValueError):
            build_payload(sample(),"2026-W01",[{"date":"2026-01-05","project":"A","code":"A","content":"X"}])


if __name__ == "__main__":
    unittest.main()
