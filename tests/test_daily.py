import base64
import json
import unittest

from report_workbench.core.daily import build_daily
from report_workbench.core.weekly import FLOW, FORM, CHILD


class DailyTest(unittest.TestCase):
    def setUp(self):
        self.cookie = "UserInfo=" + base64.b64encode(json.dumps({
            "AgencyID": 3, "DepartmentID": 6, "Realname": "测试",
            "UserGuid": "user-guid"}).encode("utf-16-le")).decode()
        self.template = {"data": {
            FLOW: json.dumps({"WorkFlowType": "项目日报", "WorkFlowGUID": "6c110924-b2ce-498a-954f-c27d3373ec92",
                              "WorkFlowInstanceID": 0, "IsInitiateWorkFlowInstance": True,
                              "WorkFlowStep": ["发起人"], "Initiateuserguid": "user-guid"}),
            "WorkFlowInstance_WorkFlowStep": "发起人",
            "WorkFlowInstance_WorkFlowStepAction": "发起流程",
            "WorkFlowInstance_SubmitWorkFlowStep": "项目经理",
        }}
        self.entry = {"date": "2026-12-21", "project": "测试项目", "code": "P1",
                      "manager": "经理", "manager_guid": "manager-guid", "hours": "8",
                      "node": "节点", "responsible": "负责人",
                      "content": "开发", "fields": {"节点名称": "节点", "WBSCode": "W1",
                      "一级节点": "一级", "工时单价": "0.00", "工时成本": "0"}}

    def test_payload(self):
        payload = build_daily(self.template, self.cookie, "2026-W52", [self.entry])
        main = json.loads(payload[FORM])["流程主表"]
        rows = json.loads(payload[CHILD])["工时日报管理"]
        self.assertEqual(main["项目日报主表_项目经理GUID"], "manager-guid")
        self.assertEqual(next(iter(rows.values()))["工时日报_工时"], "8")
        key = next(iter(rows))
        self.assertEqual(json.loads(payload[FORM])[key], rows[key])

    def test_wrong_flow(self):
        flow = json.loads(self.template["data"][FLOW])
        flow["WorkFlowType"] = "其他流程"
        self.template["data"][FLOW] = json.dumps(flow)
        with self.assertRaises(ValueError):
            build_daily(self.template, self.cookie, "2026-W52", [self.entry])

    def test_invalid_guid(self):
        flow = json.loads(self.template["data"][FLOW])
        flow["WorkFlowGUID"] = "invalid"
        self.template["data"][FLOW] = json.dumps(flow)
        with self.assertRaises(ValueError):
            build_daily(self.template, self.cookie, "2026-W52", [self.entry])

    def test_missing_wbs(self):
        del self.entry["fields"]["WBSCode"]
        with self.assertRaises(ValueError):
            build_daily(self.template, self.cookie, "2026-W52", [self.entry])
