"""Project daily workflow used by the weekly list. Field names follow the captured POST."""
import base64
import json
from uuid import UUID
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import unquote

from report_workbench.core.weekly import FLOW, FORM, CHILD, iso_week_dates

MAIN = ("AgencyID", "DepartmentID", "填报日期", "填报人", "年份", "周", "项目经理GUID")
ROW = ("项目编码", "项目经理", "四级节点", "五级节点", "六级节点", "七级节点",
       "八级节点", "九级节点", "节点名称", "WBSCode", "成本工时", "工时单价",
       "工时成本", "项目经理GUID", "日期", "项目名称", "一级节点", "二级节点",
       "三级节点", "工作内容", "工时", "附件")


def identity(cookie):
    try:
        raw = next(p.split("=", 1)[1].strip() for p in cookie.split(";")
                   if p.strip().startswith("UserInfo="))
        info = json.loads(base64.b64decode(unquote(raw)).decode("utf-16-le"))
        if not all(info.get(k) for k in ("AgencyID", "DepartmentID", "Realname", "UserGuid")):
            raise ValueError()
        return info
    except (StopIteration, ValueError, TypeError, UnicodeError):
        raise ValueError("Cookie 缺少完整用户信息，请重新登录") from None


def build_daily(template, cookie, week, entries):
    flow = json.loads(template["data"][FLOW])
    try:
        UUID(str(flow.get("WorkFlowGUID", "")))
    except ValueError:
        raise ValueError("实时流程 GUID 无效，已停止提交") from None
    if (flow.get("WorkFlowType") != "项目日报"
            or flow.get("WorkFlowInstanceID") != 0 or not flow.get("IsInitiateWorkFlowInstance")
            or flow.get("WorkFlowStep") != ["发起人"]):
        raise ValueError("实时流程类型或发起步骤与抓包不一致，已停止提交")
    route = template["data"]
    if (route.get("WorkFlowInstance_WorkFlowStep") != "发起人" or
            route.get("WorkFlowInstance_WorkFlowStepAction") != "发起流程" or
            route.get("WorkFlowInstance_SubmitWorkFlowStep") != "项目经理"):
        raise ValueError("审批步骤与正式抓包不一致，已停止提交")
    info = identity(cookie)
    if str(flow.get("Initiateuserguid", "")).lower() != str(info["UserGuid"]).lower():
        raise ValueError("流程发起人与当前 Cookie 用户不一致，请重新登录")
    dates = {d.isoformat() for d in iso_week_dates(week)}
    if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
        raise ValueError("请保留 1 至 100 条明细")
    iso = iso_week_dates(week)[0].isocalendar()
    managers = {str(e.get("manager_guid", "")).strip() for e in entries}
    if len(managers) != 1 or "" in managers:
        raise ValueError("请选择带项目经理 GUID 的项目")
    main_values = (str(info["AgencyID"]), str(info["DepartmentID"]), date.today().isoformat(),
                   str(info["Realname"]), str(iso.year), str(iso.week), next(iter(managers)))
    main = {"项目日报主表_" + k: v for k, v in zip(MAIN, main_values)}
    rows = {}
    import uuid
    for entry in entries:
        if not str(entry.get("responsible", "")).strip() or not str(entry.get("node", "")).strip():
            raise ValueError("请选择包含节点名称和负责人的项目记录")
        fields = entry.get("fields") or {}
        if not isinstance(fields, dict) or any(k not in ROW for k in fields):
            raise ValueError("项目附加字段包含未知字段")
        row = {k: "" for k in ROW}
        row.update(fields)
        row["节点名称"] = str(entry["node"]).strip()
        row.update({"项目编码": str(entry.get("code", "")).strip(),
                    "项目名称": str(entry.get("project", "")).strip(),
                    "项目经理": str(entry.get("manager", "")).strip(),
                    "项目经理GUID": str(entry.get("manager_guid", "")).strip(),
                    "日期": entry.get("date", ""), "工作内容": str(entry.get("content", "")).strip(),
                    "工时": str(entry.get("hours", ""))})
        required = ("项目编码", "项目名称", "项目经理", "项目经理GUID", "节点名称", "WBSCode",
                    "一级节点", "工时单价", "工时成本", "日期", "工作内容", "工时")
        missing = [k for k in required if row[k] in ("", None)]
        if missing:
            raise ValueError("请补充项目字段：" + "、".join(missing))
        if row["日期"] not in dates:
            raise ValueError("日期须在所选周的周一至周五")
        for key in ("工时", "工时单价", "工时成本"):
            try:
                n = Decimal(str(row[key]))
                if not n.is_finite() or n < 0 or (key == "工时" and n > 24):
                    raise InvalidOperation()
            except InvalidOperation:
                raise ValueError(key + " 须为有效非负数字，工时最多 24") from None
        rows[str(uuid.uuid4())] = {"工时日报_" + k: str(v) for k, v in row.items()}
    data = dict(route)
    data[FORM] = json.dumps({"流程主表": main, **rows}, ensure_ascii=False, separators=(",", ":"))
    data[CHILD] = json.dumps({"工时日报管理": rows}, ensure_ascii=False, separators=(",", ":"))
    return data
