"""Weekly workflow request adapter. Templates must come from a real weekly submission."""
import copy
import json
import shlex
import uuid
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlsplit

HOST = "bee.ai-paas.com"
FORM = "HtmlControlFormPostDataObject"
CHILD = "CommonChildDataTable"
FLOW = "WorkFlowInstance_WorkFlowInstanceObject"


def validate_url(url):
    u = urlsplit(url)
    if (u.scheme != "https" or u.netloc != HOST or
            u.path != "/SystemFrameWorkV3/Ajax/Task/LoadService.aspx"):
        raise ValueError("仅支持指定系统的 LoadService HTTPS 提交地址")
    query = dict(parse_qsl(u.query))
    if "TaskGuid" not in query or "FormEvent" not in query:
        raise ValueError("提交地址缺少 TaskGuid 或 FormEvent")


def parse_curl(command):
    # Parse browser Copy as cURL (bash). Never execute shell commands.
    tokens = shlex.split(command.replace("\\\n", ""))
    if not tokens or tokens[0] != "curl":
        raise ValueError("请提供浏览器 Copy as cURL (bash) 内容")
    url = body = None
    i = 1
    while i < len(tokens):
        t = tokens[i]
        if t in ("--url", "--data-raw", "--data", "--data-binary", "-d",
                 "-H", "--header", "-b", "--cookie", "-X", "--request",
                 "--compressed", "--insecure", "-k"):
            if t in ("--compressed", "--insecure", "-k"):
                i += 1
                continue
            i += 1
            if i >= len(tokens):
                raise ValueError("cURL 参数不完整")
            if t == "--url":
                url = tokens[i]
            elif t in ("--data-raw", "--data", "--data-binary", "-d"):
                body = tokens[i]
        elif t.startswith("https://"):
            url = t
        else:
            raise ValueError("不支持的 cURL 参数，请使用浏览器复制的 bash 请求")
        i += 1
    if not url or body is None:
        raise ValueError("缺少提交地址或表单")
    validate_url(url)
    data = dict(parse_qsl(body, keep_blank_values=True))
    try:
        flow = json.loads(data[FLOW])
        form = json.loads(data[FORM])
        children = json.loads(data[CHILD])
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("缺少工作流提交表单或 JSON 格式错误") from exc
    if "周报" not in str(flow.get("WorkFlowType", "")):
        raise ValueError("工作流类型不是周报，拒绝导入")
    if flow.get("WorkFlowInstanceID") != 0 or not flow.get("IsInitiateWorkFlowInstance"):
        raise ValueError("请使用新建周报的发起请求")
    if data.get("WorkFlowInstance_WorkFlowAction") != "SubmitWorkFlow":
        raise ValueError("请使用发起流程的提交请求")
    if not isinstance(form.get("流程主表"), dict) or len(children) != 1:
        raise ValueError("目前仅支持一个周报明细子表的工作流")
    table, rows = next(iter(children.items()))
    if not isinstance(rows, dict) or not rows:
        raise ValueError("请使用至少一条明细的周报请求")
    for key in rows:
        if key not in form or not isinstance(rows[key], dict):
            raise ValueError("明细在工作流表单中缺失")
    row = next(iter(rows.values()))
    if not all(any(k.endswith("_" + suffix) for k in row)
               for suffix in ("日期", "项目名称", "项目编码", "工作内容")):
        raise ValueError("明细缺少日期、项目名称、项目编码或工作内容字段")
    # Cookie/header credentials are deliberately excluded.
    return {"url": url, "data": data}


def iso_week_dates(week):
    try:
        year, number = week.split("-W")
        monday = date.fromisocalendar(int(year), int(number), 1)
    except (ValueError, TypeError):
        raise ValueError("周格式应为有效的 ISO 年份和周次") from None
    return [monday + timedelta(days=i) for i in range(5)]


def set_suffixes(record, values):
    result = copy.deepcopy(record)
    for key in result:
        for suffix, value in values.items():
            if key.endswith("_" + suffix):
                result[key] = value
                break
    return result


def build_payload(template, week, entries):
    dates = iso_week_dates(week)
    if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
        raise ValueError("请保留至少一条明细，最多 100 条")
    data = copy.deepcopy(template["data"])
    flow = json.loads(data[FLOW])
    if "周报" not in str(flow.get("WorkFlowType", "")) or flow.get("WorkFlowInstanceID") != 0:
        raise ValueError("模板不是新建周报")
    form = json.loads(data[FORM])
    children = json.loads(data[CHILD])
    table, oldrows = next(iter(children.items()))
    sample = next(iter(oldrows.values()))
    for key in oldrows:
        form.pop(key, None)
    main = form["流程主表"]
    iso = dates[0].isocalendar()
    for key in main:
        if key.endswith("_年份"):
            main[key] = str(iso.year)
        elif key.endswith("_周"):
            main[key] = str(iso.week)
        elif key.endswith("_填报日期"):
            main[key] = date.today().isoformat()
    newrows = {}
    for entry in entries:
        try:
            day = date.fromisoformat(entry["date"])
            name = entry["project"].strip()
            code = entry.get("code", "").strip()
            content = entry["content"].strip()
            extra = entry.get("fields", {})
        except (KeyError, TypeError, ValueError):
            raise ValueError("明细格式不正确") from None
        if day not in dates or not name or not code or not content:
            raise ValueError("每条明细须填写本周工作日、项目名称、编码和工作内容")
        if not isinstance(extra, dict):
            raise ValueError("项目附加字段须为 JSON 对象")
        auto = {}
        for key in sample:
            for suffix, field in (("项目GUID", "project_guid"), ("项目ID", "project_id"),
                                  ("项目经理", "manager"), ("项目经理GUID", "manager_guid")):
                if key.endswith("_" + suffix) and entry.get(field):
                    auto[key] = entry[field]
        extra = {**auto, **extra}
        # Project-specific values must not silently carry over from another project.
        original_codes = [str(v) for k, v in sample.items() if k.endswith("_项目编码")]
        sensitive = {k for k, v in sample.items()
                     if v not in (None, "", 0, False) and any(
                         k.endswith("_" + suffix) for suffix in
                         ("项目经理", "项目经理GUID", "WBSCode", "一级节点", "二级节点",
                          "三级节点", "四级节点", "五级节点", "六级节点", "七级节点",
                          "八级节点", "九级节点", "节点名称", "工时单价"))}
        if original_codes and code not in original_codes and sensitive - set(extra):
            raise ValueError("新项目需要填写模板中的项目相关字段：" + "、".join(sorted(sensitive - set(extra))))
        row = set_suffixes(sample, {"日期": day.isoformat(), "项目名称": name,
                                    "项目编码": code, "工作内容": content})
        # Explicit project metadata overrides use full field names.
        if any(k not in row for k in extra):
            raise ValueError("项目附加字段包含模板中不存在的字段")
        protected = {k for k in row if any(k.endswith("_" + s)
                     for s in ("日期", "项目名称", "项目编码", "工作内容"))}
        if protected & set(extra):
            raise ValueError("请在明细表单中修改日期、项目和工作内容")
        row.update(extra)
        key = str(uuid.uuid4())
        newrows[key] = row
        form[key] = row
    data[FORM] = json.dumps(form, ensure_ascii=False, separators=(",", ":"))
    data[CHILD] = json.dumps({table: newrows}, ensure_ascii=False, separators=(",", ":"))
    data["WorkFlowInstance_WorkFlowInstanceObject"] = json.dumps(flow, ensure_ascii=False, separators=(",", ":"))
    validate_url(template["url"])
    return data
