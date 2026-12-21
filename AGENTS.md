# 开发协作说明

## 项目入口

- 网页入口为 `app.py`，日常启动使用 `launch.py`。
- MCP 入口为 `report_mcp.py`，通过 stdio 通信。
- 核心报告逻辑位于 `report_workbench/core/`。
- 企业微信和内管接口位于 `report_workbench/integrations/`。
- 网页模板和静态资源分别位于 `templates/`、`static/`。

## 验证

运行 `python3 -m unittest discover -s tests -v`。MCP 测试需要安装 `requirements-mcp.txt`。前端改动可运行 `node --check static/app.js` 和 `node --check static/report-nav.js`。

文档截图使用 `python3 tools/render_showcase.py` 生成，需 Playwright 和 Chrome。截图只使用虚构数据。

## 数据与操作

- 不提交 `private/`、Cookie、账号密码或真实业务日报。
- 测试使用临时目录和模拟响应，不执行真实提交。
- 保留 MCP 的预览确认流程。提交结果不确定时提示用户先核查。
- 修改登录或接口逻辑时同步更新测试和 `docs/` 中的说明。
