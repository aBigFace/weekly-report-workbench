# 本地报告 MCP

支持使用 stdio MCP 的 Codex、Claude Desktop、Cursor、VS Code 等客户端。需要 Python 3.10+。企微扫码依赖本机 Google Chrome、网络和 Playwright。内管系统需要能够访问内网。

## 安装

在项目目录运行：

```bash
python3 setup_mcp.py --client codex --install
```

Windows 可使用 `py -3 setup_mcp.py --client codex`。脚本创建项目内的 `.venv-mcp`、安装依赖并将 MCP 注册到所选客户端。可将 `codex` 换为 `claude`、`cursor` 或 `vscode`。省略 `--install` 可仅输出配置。已安装时可添加 `--config-only` 跳过依赖安装。

Codex 也可以直接运行 `codex mcp add weekly-report -- /绝对路径/.venv-mcp/bin/python /绝对路径/report_mcp.py`。Windows 使用虚拟环境的 `Scripts/python.exe`。

## 自动更新

通过 `setup_mcp.py --install` 首次安装时默认启用。MCP 启动后在后台检查官方 GitHub 仓库的 `main`，下载新版本并在独立目录安装依赖、检查导入。准备成功后，下次启动 MCP 时使用新版本。当前会话继续运行原版本。网络或安装失败时保留上一个可用版本，登录会话和草稿始终保存在共享数据目录。

已有安装可在项目目录启用或暂停更新。

```bash
python3 setup_mcp.py --enable-auto-update
python3 setup_mcp.py --disable-auto-update
```

Windows 将 `python3` 换为 `py -3`。如需回退上一版本并暂停更新，运行：

```bash
python3 setup_mcp.py --rollback
```

操作后重新加载 MCP 客户端。更新状态保存在共享数据目录的 `updates/status.json`。版本和独立环境保存在 `updates/releases/`。自动更新仅管理 MCP 运行版本，网页源码仍通过 Git 更新。首次下载依赖需要联网和额外磁盘空间。

手动配置时将输出合并到客户端的 MCP 配置中，保留原有服务。Cursor 使用项目的 `.cursor/mcp.json`，Claude Desktop 使用其本机配置文件，VS Code 使用工作区 `.vscode/mcp.json`。Codex 使用用户配置中的 `mcp_servers`。重启客户端或重新加载 MCP 配置。

## 使用

按日报撰写、周报生成、日报查询、项目查询和工作台登录分类的可复制指令见 [README 使用方式](../README.md#使用方式)。每条指令均指定 MCP `weekly-report`。周报生成只保存草稿，日报提交需明确确认预览。

说“请使用 MCP `weekly-report` 帮我打开日报工作台”或“请使用 MCP `weekly-report` 帮我打开周报工作台”。也可调用 `open_workbench`，传入 `view="daily"` 或 `view="weekly"`。

说“请使用 MCP `weekly-report` 根据企微日报生成本周周报”。工具 `generate_weekly_draft` 默认读取中国时区本周周一至周五的已提交日报，也可传入 ISO 周次，如 `2026-W51`。已有工作内容、项目选择和手动跳过的日期会保留。生成结果保存为共享周报草稿，网页打开后可核对并选择项目。日报内容按日期合并原文，提交前可自行润色。工具不会正式提交周报。

直接说“请使用 MCP `weekly-report` 帮我写今天的日报”。先读取 `daily_template` 获取题目和汇报对象，结合你提供的工作内容或已提交日志撰写。使用 `save_daily_draft` 保存本机草稿，`load_daily_draft` 读取。使用 `preview_daily` 校验并展示内容。用户确认后才调用 `submit_daily`。

未登录时，调用相关工具会打开本机浏览器登录页。企微显示扫码二维码，内管系统显示账号密码表单。完成登录后重新调用工具。也可直接调用 `login`，参数为 `wecom` 或 `platform`。

`list_daily_logs` 支持分页，`daily_log_detail` 读取详情，`search_projects` 查询内管项目，`login_status` 检查登录。MCP 和网页共用用户级数据目录，日报草稿也可在网页日报页恢复。目录位置见 [README](../README.md#数据与提交)。请勿分享凭证。登录页仅监听本机并短时有效。提交超时或结果不明确时，请先在企微核查。

## 登录验证

日报只验证企业微信。周报验证企业微信和内管系统。MCP 可调用 `login_status`，传入 `report_type="daily"` 或 `report_type="weekly"`。网络连接失败时请稍后重试，登录失效时使用 `login` 重新登录对应系统。
