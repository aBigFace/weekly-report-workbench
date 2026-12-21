# 本地报告 MCP

支持使用 stdio MCP 的 Codex、Claude Desktop、Cursor、VS Code 等客户端。需要 Python 3.10+。企微扫码依赖本机 Google Chrome、网络和 Playwright。内管系统需要能够访问内网。

## 安装

在项目目录运行：

```bash
python3 setup_mcp.py --client codex --install
```

Windows 可使用 `py -3 setup_mcp.py --client codex`。脚本创建项目内的 `.venv-mcp`、安装依赖并将 MCP 注册到所选客户端。可将 `codex` 换为 `claude`、`cursor` 或 `vscode`。省略 `--install` 可仅输出配置。已安装时可添加 `--config-only` 跳过依赖安装。

Codex 也可以直接运行 `codex mcp add weekly-report -- /绝对路径/.venv-mcp/bin/python /绝对路径/report_mcp.py`。Windows 使用虚拟环境的 `Scripts/python.exe`。

手动配置时将输出合并到客户端的 MCP 配置中，保留原有服务。Cursor 使用项目的 `.cursor/mcp.json`，Claude Desktop 使用其本机配置文件，VS Code 使用工作区 `.vscode/mcp.json`。Codex 使用用户配置中的 `mcp_servers`。重启客户端或重新加载 MCP 配置。

## 使用

直接说“帮我写今天的日报”。先读取 `daily_template` 获取题目和汇报对象，结合你提供的工作内容或已提交日志撰写。使用 `save_daily_draft` 保存本机草稿，`load_daily_draft` 读取。使用 `preview_daily` 校验并展示内容。用户确认后才调用 `submit_daily`。

未登录时，调用相关工具会打开本机浏览器登录页。企微显示扫码二维码，内管系统显示账号密码表单。完成登录后重新调用工具。也可直接调用 `login`，参数为 `wecom` 或 `platform`。

`list_daily_logs` 支持分页，`daily_log_detail` 读取详情，`search_projects` 查询内管项目，`login_status` 检查登录。MCP 和网页共用用户级数据目录，日报草稿也可在网页日报页恢复。目录位置见 [README](../README.md#数据与提交)。请勿分享凭证。登录页仅监听本机并短时有效。提交超时或结果不明确时，请先在企微核查。
