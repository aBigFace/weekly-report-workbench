"""Read the platform's new-workflow page to build a local submission schema."""
import json
import re
from html import unescape
from html.parser import HTMLParser

import requests
from report_workbench.integrations import platform_http

from report_workbench.core.weekly import FLOW, FORM, CHILD

BASE = "https://bee.ai-paas.com/SystemFrameWorkV3"
CENTER = "CRM.CustomizedWCFUI.ServiceFactory.WorkFlow.WorkFlowCenter.LoadDataGrid"
TASK = "CRM.CustomizedWCFUI.ServiceFactory.WorkFlow.WorkFlow_CommonWorkFlow_Process.LoadDataGrid"


class Controls(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.controls = []

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            self.controls.append(dict(attrs))


def schema_from_page(page):
    parser = Controls()
    parser.feed(page)
    flow = next((c.get("value", "") for c in parser.controls if c.get("name") == FLOW), "")
    try:
        obj = json.loads(flow)
    except ValueError:
        raise ValueError("未读取到流程，请检查 Cookie 或登录状态") from None
    if (obj.get("WorkFlowType") != "项目日报" or obj.get("WorkFlowInstanceID") != 0
            or obj.get("IsInitiateWorkFlowInstance") is not True):
        raise ValueError("页面未返回新建周报流程")
    # A new initiation gets a fresh WorkFlowGUID. The captured POST supplies
    # the project-daily form schema; controls may be rendered dynamically.
    from uuid import UUID
    try:
        UUID(str(obj.get("WorkFlowGUID", "")))
    except ValueError:
        raise ValueError("发起页缺少有效流程 GUID") from None
    def value(name):
        return next((c.get("value", "") for c in parser.controls if c.get("name") == name), "")
    steps = [c.get("value", "") for c in parser.controls
             if c.get("name") == "WorkFlowInstance_SubmitWorkFlowStep"]
    if len(steps) != 1:
        raise ValueError("周报流程存在多个或缺少下一审批步骤，无法自动确定")
    data = {
        FLOW: flow,
        "WorkFlowInstance_WorkFlowStep": value("WorkFlowInstance_WorkFlowStep"),
        "WorkFlowInstance_WorkFlowStepAction": value("WorkFlowInstance_WorkFlowStepAction"),
        "WorkFlowInstance_SubmitWorkFlowStep": steps[0],
        "WorkFlowInstance_DisableSystemConditionJump": "false",
        "WorkFlowInstance_IsCallWorkFlowProcessRouting": "true",
        "WorkFlowInstance_WorkFlowAction": "SubmitWorkFlow",
    }
    from urllib.parse import urlencode
    url = BASE + "/Ajax/Task/LoadService.aspx?" + urlencode({
        "IsMenu": "true", "TaskName": "工作流", "TaskGuid": TASK,
        "WCFUITaskGuid": TASK, "FormEvent": "0", "SubmitFormEventDealer": ""})
    return {"url": url, "data": data}


def discover(cookie):
    headers = {"Cookie": cookie}
    errors = []
    for name in ("项目日报",):
        try:
            r = platform_http.request("GET", BASE + "/Service." + CENTER + ".aspx", params={
                "Method": "LoadInitiateWorkFlowPage", "MethodName": name + " - 发起流程",
                "WorkFlowType": name}, headers=headers, timeout=20)
            if r.status_code != 200:
                errors.append("平台返回 HTTP " + str(r.status_code))
                continue
            return schema_from_page(r.text)
        except requests.RequestException:
            errors.append("无法连接平台")
        except ValueError as exc:
            errors.append(str(exc))
    raise ValueError("自动读取失败：" + "；".join(dict.fromkeys(errors)))

def selector_name(cookie):
    import base64
    from urllib.parse import unquote
    try:
        info = next(part.split("=", 1)[1].strip() for part in cookie.split(";")
                    if part.strip().startswith("UserInfo="))
        obj = json.loads(base64.b64decode(unquote(info)).decode("utf-16-le"))
        return str(obj.get("Realname") or obj.get("Username") or "")
    except (StopIteration, ValueError, UnicodeError, TypeError):
        return ""


def project_list(cookie, page=0, keyword=""):
    from datetime import datetime
    from urllib.parse import quote
    name = selector_name(cookie)
    if not name:
        raise ValueError("Cookie 中缺少用户信息，请重新登录")
    safe_name = name.replace("'", "''")
    where = f"(负责人='{safe_name}' or     CHARINDEX('{safe_name}',协同人)>0    ) and IsFinished=1"
    params = {
        "IsMenu": "True", "TaskName": "",
        "TaskGuid": "66decd88-dfa2-4814-9e31-9fa0e1736d6f",
        "WCFUITaskGuid": "88cad3b8-7bca-4fdd-9997-0a5627bf968d",
        "LoadGridDataEventDealer": "CustomizedWCFUI.ServiceFactory.UserCustomizedDataSelector.UserCustomizedDataSelectorClass|LoadGridDataEvent",
        "Version": datetime.now().strftime("%Y/%m/%d %H:%M:%S"),
    }
    body = {"IsAllowSelectMulti": "true", "ExtraStrWhere": where,
            "MenuCode": "af4a0039-28af-43fd-8c86-b40ccbd5b65b",
            "UserCustomizedSQL": "", "IsJQuery": "true", "pagenum": str(page),
            "pagesize": "30", "LoadDataTimesCounter": "1"}
    if keyword:
        body["SearchKeyword"] = keyword
    try:
        r = platform_http.request("POST", BASE + "/Ajax/Task/LoadData.aspx", params=params, data=body,
                          headers={"Cookie": cookie, "X-Requested-With": "XMLHttpRequest"},
                          timeout=25)
        if r.status_code != 200:
            raise ValueError("项目查询失败，HTTP " + str(r.status_code))
        result = r.json()
    except requests.RequestException:
        raise ValueError("无法连接项目选择器") from None
    except (ValueError, TypeError) as exc:
        raise ValueError("项目选择器返回异常，请检查登录状态：" + str(exc)[:100]) from None
    if not isinstance(result, dict) or not isinstance(result.get("DataList"), list):
        raise ValueError("项目选择器返回结构未知")
    projects = []
    for row in result["DataList"]:
        if not isinstance(row, dict):
            continue
        def pick(*keys):
            return next((str(row[k]) for k in keys if row.get(k) not in (None, "")), "")
        title = pick("项目名称", "工时日报_项目名称", "ProjectName")
        code = pick("项目编码", "工时日报_项目编码", "ProjectCode")
        if not title:
            continue
        metadata = {}
        for field in ("节点名称", "WBSCode", "一级节点", "二级节点", "三级节点", "四级节点",
                      "五级节点", "六级节点", "七级节点", "八级节点", "九级节点",
                      "成本工时", "工时单价", "工时成本"):
            value = row.get("工时日报_" + field, row.get(field, ""))
            if value not in ("", None):
                metadata[field] = str(value)
        projects.append({"fields": metadata, "name": title, "code": code,
                         "node": pick("节点名称"),
                         "responsible": pick("负责人"),
                         "responsible_guid": pick("负责人GUID"),
                         "id": pick("项目ID", "ProjectID"),
                         "guid": pick("项目GUID", "ProjectGuid"),
                         "record_id": pick("ID", "DataGridRowID"),
                         "manager": pick("项目经理", "工时日报_项目经理", "ProjectManager"),
                         "manager_guid": pick("项目经理GUID", "工时日报_项目经理GUID")})
    return {"projects": projects, "more": len(result["DataList"]) >= 30}
