"""Validate only the sessions required by the selected report."""
import requests

from report_workbench.integrations import credentials, discover, wecom_daily, wecom_session


def check_wecom():
    try:
        config = wecom_session.saved_config()
        if not config:
            return "missing"
        wecom_daily.read_template(config)
        return "valid"
    except requests.RequestException:
        return "unavailable"
    except (ValueError, KeyError, OSError):
        return "expired"


def check_platform():
    try:
        cookie = credentials.load_cookie()
        if not cookie:
            return "missing"
        discover.discover(cookie)
        return "valid"
    except requests.RequestException:
        return "unavailable"
    except (ValueError, KeyError, OSError) as exc:
        return "unavailable" if "无法连接" in str(exc) else "expired"


def check_report(report_type):
    if report_type not in ("daily", "weekly"):
        raise ValueError("报告类型须为 daily 或 weekly")
    result = {"wecom": check_wecom()}
    if report_type == "weekly":
        result["platform"] = check_platform()
    return result
