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
  <a href="#打开本地工作台">打开工作台</a> ·
  <a href="#使用方式">使用方式</a> ·
  <a href="#界面预览">界面预览</a> ·
  <a href="#项目结构">项目结构</a> ·
  <a href="docs/mcp.md">MCP 指南</a>
</p>

# 报告工作台

在 Codex 等工具里说一句「请使用 MCP `weekly-report` 帮我写今天的日报」，即可读取企业微信日志、整理草稿并预览。也可以打开本地工作台，按项目和日期填写周报。

## 快速安装

仓库公开。准备 Git、Python 3.10+ 和目标客户端。企业微信扫码需要 Google Chrome。

选择你的客户端，展开对应的安装说明。命令会克隆仓库、安装依赖并注册 MCP。已克隆过的用户可进入项目目录，直接运行对应的 `setup_mcp.py` 命令。

<details>
<summary><strong>Codex</strong> · 展开安装步骤</summary>

需要 Codex CLI 可在终端运行。已有同名服务时安装器会保留原配置。

**macOS / Linux**

```bash
git clone https://github.com/aBigFace/weekly-report-workbench.git && cd weekly-report-workbench && python3 setup_mcp.py --client codex --install
```

**Windows · PowerShell**

```powershell
git clone https://github.com/aBigFace/weekly-report-workbench.git; if ($LASTEXITCODE -eq 0) { cd weekly-report-workbench; py -3 setup_mcp.py --client codex --install }
```

重新启动 Codex 或新建会话。然后说「请使用 MCP `weekly-report` 帮我写今天的日报」。

</details>

<details>
<summary><strong>Claude Desktop</strong> · 展开安装步骤</summary>

需要已安装 Claude Desktop。安装器会合并本机 Claude 配置。

**macOS / Linux**

```bash
git clone https://github.com/aBigFace/weekly-report-workbench.git && cd weekly-report-workbench && python3 setup_mcp.py --client claude --install
```

**Windows · PowerShell**

```powershell
git clone https://github.com/aBigFace/weekly-report-workbench.git; if ($LASTEXITCODE -eq 0) { cd weekly-report-workbench; py -3 setup_mcp.py --client claude --install }
```

完全退出并重新打开 Claude Desktop。然后说「请使用 MCP `weekly-report` 帮我写今天的日报」。

</details>

<details>
<summary><strong>Cursor</strong> · 展开安装步骤</summary>

需要已安装 Cursor。安装器会合并用户级 MCP 配置。

**macOS / Linux**

```bash
git clone https://github.com/aBigFace/weekly-report-workbench.git && cd weekly-report-workbench && python3 setup_mcp.py --client cursor --install
```

**Windows · PowerShell**

```powershell
git clone https://github.com/aBigFace/weekly-report-workbench.git; if ($LASTEXITCODE -eq 0) { cd weekly-report-workbench; py -3 setup_mcp.py --client cursor --install }
```

重新加载 Cursor，在 MCP 设置中查看 weekly-report。然后说「请使用 MCP `weekly-report` 帮我写今天的日报」。

</details>

<details>
<summary><strong>VS Code</strong> · 展开安装步骤</summary>

需要已安装 VS Code，并启用支持 MCP 的聊天功能。安装器会合并用户级 MCP 配置。

**macOS / Linux**

```bash
git clone https://github.com/aBigFace/weekly-report-workbench.git && cd weekly-report-workbench && python3 setup_mcp.py --client vscode --install
```

**Windows · PowerShell**

```powershell
git clone https://github.com/aBigFace/weekly-report-workbench.git; if ($LASTEXITCODE -eq 0) { cd weekly-report-workbench; py -3 setup_mcp.py --client vscode --install }
```

重新加载 VS Code，在 MCP 服务列表中启动 weekly-report。然后说「请使用 MCP `weekly-report` 帮我写今天的日报」。

</details>

安装器会保留其他 MCP 服务，修改现有 JSON 配置前会创建备份。更多细节见 [MCP 安装指南](docs/mcp.md)。

首次安装默认启用 MCP 后台更新。新版本准备完成后，在下次启动 MCP 时生效。已有安装的启用、暂停和回退命令见 [自动更新](docs/mcp.md#自动更新)。

## 使用方式

以下说法可直接复制到已安装 MCP 的客户端。将日期、周次和项目关键词替换为自己的内容即可。

### 日报撰写与提交

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 请使用 MCP `weekly-report` 帮我写今天的日报 | 读取模板，整理工作内容，保存草稿并预览 |
| 请使用 MCP `weekly-report` 读取我今天的日报草稿 | 读取本机共享草稿 |
| 请使用 MCP `weekly-report` 把这段工作内容整理进今天的日报草稿，先不要提交 | 按模板保存草稿 |
| 请使用 MCP `weekly-report` 预览今天的日报和汇报对象 | 校验字段并展示待提交内容 |
| 请使用 MCP `weekly-report` 确认提交这份日报 | 提交已确认的预览，请在企微核查结果 |

### 周报生成

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 请使用 MCP `weekly-report` 根据企微日报生成本周周报 | 按日期填充周报草稿，保留已有内容 |
| 请使用 MCP `weekly-report` 根据企微日报生成 2026-W51 的周报草稿 | 按指定 ISO 周次生成草稿 |
| 请使用 MCP `weekly-report` 打开周报工作台让我核对草稿 | 打开网页核对内容、选择项目 |

### 日报查询

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 请使用 MCP `weekly-report` 看一下我提交的日报 | 分页读取企微日志列表 |
| 请使用 MCP `weekly-report` 查看我上周已提交日报的详情 | 翻页查找对应记录并读取详情 |

### 项目查询

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 请使用 MCP `weekly-report` 帮我找客户服务项目 | 按关键词查询内管系统项目 |
| 请使用 MCP `weekly-report` 查询项目编码包含 CP2024 的项目 | 查询匹配项目，必要时翻页 |

### 工作台与登录

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 请使用 MCP `weekly-report` 帮我打开工作台 | 打开本地周报工作台 |
| 请使用 MCP `weekly-report` 帮我打开日报工作台 | 打开今天的日报页面 |
| 请使用 MCP `weekly-report` 检查日报登录状态 | 验证企业微信会话 |
| 请使用 MCP `weekly-report` 检查周报登录状态 | 验证企业微信和内管系统会话 |
| 请使用 MCP `weekly-report` 打开企业微信扫码登录 | 打开本机企微登录窗口 |
| 请使用 MCP `weekly-report` 打开内管系统登录 | 打开本机内管登录窗口 |

### 日报定时任务

在日报工作台的「汇报设置 → 日报定时任务」中选择时间、星期和执行方式，也可以直接对 AI 说

| 在工具里这样说 | 工作台提供的能力 |
| --- | --- |
| 请使用 MCP `weekly-report` 每周一到周五 18:00 提醒我核对日报草稿 | 设置提醒任务 |
| 请使用 MCP `weekly-report` 每周一到周五 18:00 自动提交当天已保存的日报，我明确授权 | 设置自动提交任务 |
| 请使用 MCP `weekly-report` 查看日报定时任务 | 查看设置和最近执行状态 |
| 请使用 MCP `weekly-report` 暂停日报定时任务 | 保留设置并暂停 |
| 请使用 MCP `weekly-report` 删除日报定时任务 | 删除任务并移除系统定时器 |

时间使用中国时区。任务使用当天已保存的草稿，缺少草稿或登录失效时不会提交。自动提交需要明确授权，提交前会检查当天已有记录。详细说明见 [定时任务](docs/mcp.md#日报定时任务)。

首次使用时按提示在本机浏览器扫码登录企业微信。查询项目或提交周报时登录内管系统。MCP 和网页共用本机登录会话，登录一次即可在两端使用。会话过期或主动退出后需要重新登录。

## 界面预览

以下截图来自真实前端，使用虚构演示数据。

### 周报工作台

![周报工作台，包含日期时间轴、项目设置和每日内容](docs/assets/weekly.png)

### 日报填写

![日报填写页面，包含今日工作、明日计划和汇报对象](docs/assets/daily.png)

## 打开本地工作台

想直接看到可操作的 GUI，请先克隆项目并进入项目目录，然后启动本地网页工作台。

```bash
git clone https://github.com/aBigFace/weekly-report-workbench.git
cd weekly-report-workbench
```

**macOS / Linux**

```bash
python3 launch.py
```

**Windows · PowerShell**

```powershell
py -3 launch.py
```

也可以在项目目录双击 macOS 的 `周报工作台.command` 或 Windows 的 `周报工作台.bat`。首次启动可能需要联网安装依赖。启动后浏览器会自动打开 [本地工作台](http://127.0.0.1:8765/)，也可手动访问该地址。保持终端开启，按 Ctrl+C 停止服务。

在页面顶部选择 **日报** 或 **周报**。日报默认显示今天；首次使用请按页面提示登录企业微信。周报涉及项目查询和正式提交时需要登录内管系统。

### 在 AI 客户端里打开 GUI

在 Codex 等具备本地终端能力的客户端中，可以直接说「打开本地日报工作台的 GUI 界面」或「打开本地周报工作台」。请让客户端在已克隆的项目目录运行 `python3 launch.py`（Windows 使用 `py -3 launch.py`），并打开 `http://127.0.0.1:8765/`。需要查看日报时，点击顶部的 **日报**。MCP 工具调用与本地网页可分别使用，打开网页需要本地运行服务。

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

登录会话和草稿保存在用户级 `report-workbench` 目录。macOS 位于 `~/Library/Application Support/report-workbench`，Windows 位于 `%LOCALAPPDATA%\report-workbench`，Linux 位于 `${XDG_DATA_HOME:-~/.local/share}/report-workbench`。可用 `REPORT_WORKBENCH_DATA_DIR` 指定共享目录，两端须使用相同路径。首次启动会将旧项目 `private/` 中的会话和草稿复制到共享目录，保留原文件。请勿上传或分享这些目录。

预览不会提交数据，正式提交前应确认内容和汇报对象。网络超时或结果不明确时，请先到原系统核查，避免重复提交。附件上传尚未接入。
