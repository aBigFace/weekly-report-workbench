<p align="center">
  <img src="docs/assets/cover.svg" alt="报告工作台，本地 MCP 与周报日报工作流" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/MCP-stdio-176B52" alt="MCP stdio">
  <img src="https://img.shields.io/badge/运行方式-本地部署-527667" alt="本地部署">
</p>

<p align="center">
  <a href="#快速安装">快速安装</a> ·
  <a href="#使用方式">使用方式</a> ·
  <a href="#界面预览">界面预览</a> ·
  <a href="#项目结构">项目结构</a> ·
  <a href="docs/mcp.md">MCP 指南</a>
</p>

# 报告工作台

在 Codex 等工具里说一句「帮我写今天的日报」，即可读取企业微信日志、整理草稿并预览。也可以打开本地工作台，按项目和日期填写周报。

## 快速安装

仓库为私有。请先获得仓库访问权限，并通过 `gh auth login` 登录 GitHub CLI。需要 Git、GitHub CLI、Python 3.10+ 和目标客户端。企微扫码需要 Google Chrome。

**macOS / Linux · Codex**

```bash
gh repo clone aBigFace/weekly-report-workbench && cd weekly-report-workbench && python3 setup_mcp.py --client codex --install
```

**Windows · PowerShell**

```powershell
gh repo clone aBigFace/weekly-report-workbench; if ($LASTEXITCODE -eq 0) { cd weekly-report-workbench; py -3 setup_mcp.py --client codex --install }
```

安装器创建虚拟环境、安装依赖并注册 MCP。将 `codex` 换成 `claude`、`cursor` 或 `vscode` 可配置其他客户端。重新加载客户端后即可使用。已有同名 Codex 服务会保留原配置，详情见 [MCP 安装指南](docs/mcp.md)。

## 使用方式

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 帮我写今天的日报 | 读取日报模板，整理工作内容，保存草稿并预览 |
| 看一下我提交的日报 | 分页读取企微日志列表和详情 |
| 帮我找客户服务项目 | 查询内管系统项目 |
| 确认提交这份日报 | 使用已确认的预览提交，返回结果供核查 |

首次使用时按提示在本机浏览器扫码登录企业微信。查询项目或提交周报时登录内管系统。登录凭证保存在本机私有目录。

## 界面预览

以下截图来自真实前端，使用虚构演示数据。

### 周报工作台

![周报工作台，包含日期时间轴、项目设置和每日内容](docs/assets/weekly.png)

### 日报填写

![日报填写页面，包含今日工作、明日计划和汇报对象](docs/assets/daily.png)

## 本地网页

Windows 双击 `周报工作台.bat`，macOS 双击 `周报工作台.command`。也可以运行：

```bash
python3 launch.py
```

浏览器打开 `http://127.0.0.1:8765/`。首次运行可能需要联网安装依赖。保持终端窗口开启，按 Ctrl+C 停止服务。

## 项目结构

```text
├── app.py                     # 本地网页入口
├── report_mcp.py              # MCP 服务入口
├── mcp_login.py               # 本地登录页面
├── setup_mcp.py               # 客户端安装与配置
├── launch.py                  # 网页启动与环境检查
├── report_workbench/
│   ├── core/                  # 周报、日报和草稿逻辑
│   ├── integrations/          # 企业微信与内管系统接口
│   └── paths.py               # 本地数据路径
├── templates/                 # 网页模板
├── static/                    # 页面样式与交互
├── docs/                      # 使用说明、核对记录和截图
├── tools/                     # 文档截图工具
└── tests/                     # 自动化测试
```

## 开发与验证

```bash
python3 -m unittest discover -s tests -v
```

截图可通过 `python3 tools/render_showcase.py` 重新生成，需要安装项目依赖及 Chrome。脚本只使用演示数据。

- [MCP 使用说明](docs/mcp.md)
- [企业微信日报提交分析](docs/wecom-submission.md)
- [内管流程核对记录](docs/verification.md)
- [开发协作说明](AGENTS.md)

## 数据与提交

`private/` 包含本地凭证和草稿，已被 Git 忽略。请勿上传或分享该目录。预览不会提交数据，正式提交前应确认内容和汇报对象。网络超时或结果不明确时，请先到原系统核查，避免重复提交。附件上传尚未接入。
