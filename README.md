# 快速填写项目工作周报

周报通过原系统的「项目日报」工作流生成。核对详情见 [核对记录](核对记录.md)。

## 一条命令安装 MCP

仓库目前为私有仓库。使用者需要先获得 GitHub 仓库访问权限，并登录 GitHub CLI（`gh auth login`）。本机需安装 Git、GitHub CLI、Python 3.10+ 和目标客户端。企微扫码还需 Google Chrome。

macOS / Linux，运行后自动安装依赖并注册到 Codex。

```bash
gh repo clone aBigFace/weekly-report-workbench && cd weekly-report-workbench && python3 setup_mcp.py --client codex --install
```

Windows PowerShell

```powershell
gh repo clone aBigFace/weekly-report-workbench; if ($LASTEXITCODE -eq 0) { Set-Location weekly-report-workbench; py -3 setup_mcp.py --client codex --install }
```

其他客户端可将 `codex` 改为 `claude`、`cursor` 或 `vscode`。安装器会合并客户端配置，已有 JSON 配置会先备份。Codex 已存在同名服务时保留原配置。安装后重新加载客户端，直接说“帮我写今天的日报”。

首次使用按提示在本机浏览器登录企业微信或内管系统。账号凭证和草稿保存在本机私有目录。已克隆的项目更新时运行 `git pull`，需要更新依赖时重新执行安装器。

详细说明见 [MCP 使用说明](MCP使用说明.md)。

## 快捷启动

- Windows 双击 `周报工作台.bat`。
- macOS 双击 `周报工作台.command`。若提示没有执行权限，在终端进入项目目录后运行 `chmod +x 周报工作台.command`。

脚本检查 Python 3.9 及以上版本和 venv，优先复用当前可用的兼容依赖。缺少依赖时会创建对应系统的虚拟环境并安装 requirements.txt。首次安装需要联网。

Windows 缺少 Python 时可选择通过 winget 安装 Python 3.12。macOS 检测到 Homebrew 时可选择安装。没有这些工具时，按提示从 Python 官网安装后重新运行。

启动后自动打开 http://127.0.0.1:8765/ 。保持终端窗口打开，按 Ctrl+C 停止服务。若周报服务已经运行，脚本会打开已有页面。端口被其他程序占用时可通过 PORT 环境变量设置新端口。

依赖安装失败时请检查网络和企业代理证书。可通过 PIP_CERT 指定受信任的证书文件。

也可以手动启动

```bash
python3 launch.py
```

## 使用

1. 使用平台账号密码登录，或保存当前登录 Cookie。
2. 点击选择项目，选择全局默认项目。项目业务字段随项目带入，缺失的必填字段在该区域补充。
3. 选择周次，填写每日内容和工时，可添加或删除明细。
4. 点击提交周报，系统自动检查流程和字段，通过后提交到正式平台。

若实时流程类型、发起人与审批步骤不匹配，程序会停止提交。正式写入尚需使用者验证。超时或结果不明确时先到原系统核查，避免重复提交。

## 测试

```bash
python3 -m unittest discover -s tests -v
```

## 草稿

每日内容、工时、项目业务字段和选中的周次自动保存至后端 `private/weekly-drafts.json`。刷新后自动恢复。清空本周草稿仅删除该周记录。该文件已加入 .gitignore，Cookie 不写入草稿。备份时请保护其中的业务内容。

Cookie 单独保存在 `private/credentials.json`，文件权限为 0600。文件内容为明文登录凭证，请保护本机账户并避免共享该文件。页面支持更新和清除 Cookie。未设置文件时可使用 `BEE_COOKIE` 环境变量。

## 账号密码登录

登录设置支持通过原系统 AJAX 登录协议直接登录。账号密码仅在本次请求内使用，成功后将会话 Cookie 保存到私有凭证文件。协议已根据前端源码核对，真实账号登录需由使用者验证。
## 周报与日报

顶部提供「周报」和「日报」两个入口。报告读写使用 HTTPS 协议。企业微信登录使用 Playwright 和本机 Google Chrome 加载官方扫码页面。

- 周报通过项目平台账号密码协议登录，选择项目后自动读取流程并提交。
- 日报读取企微模板及默认汇报对象，填写今日工作、明日计划和其他事项后提交。附件上传暂未接入。
- 进入工作台时验证企微会话。未登录或过期时弹出二维码，使用手机企业微信扫码确认后自动保存会话到 private 目录。日报页也可重新扫码。需安装 Google Chrome。
- 日报提交请求依据页面脚本构造，真实提交响应尚待首次正常提交核验。结果不明时请先在企微核查，避免重复提交。

周报页可按所选周通过协议读取企微「我提交的」日报，填充空白日期。项目和工时由用户设置。

保存的 HTML 可用 `python3 extract_saved_daily.py "日报.html"` 离线提取已渲染回答。
