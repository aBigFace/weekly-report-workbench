# 企业微信今日日报提交分析

## 结论

已从保存的日报页面脚本定位新建汇报的提交逻辑，并通过已登录会话读取现有日报元数据核对题目结构。尚未抓取真实提交请求，也未发送任何日报。以下提交参数来自静态代码，最终网络请求与成功响应仍需在正常手动提交时核实。

## 入口与证据

- 页面入口为 `https://doc.weixin.qq.com/journal/create?docid=<日报文档ID>`，登录后可填写今日工作、明日计划、其他事项和附件。
- 本地证据来自用户保存的 `日报_files/forms-54ab59b34725dc6c.js`，可搜索 `formFill/prevSubmit`、`SubmitAnswer`、`submitCgiParam`。
- 脚本将参数逐项加入 FormData，遇到对象先执行 JSON.stringify，再追加 `f=json`，以 POST 请求 `/formcol/answer_page`。
- 当前项目的读取接口也使用此路径，读取请求中的 `type=11` 用于详情，不能直接作为新建提交参数。

## 新建汇报参数

静态代码中的新建分支构造如下结构。尖括号代表运行时获取的值，示例不包含实际凭证。

| 参数 | 新建时的来源或结构 |
| --- | --- |
| `form_id` | 页面状态 `timeline.baseFormId` |
| `form_reply` | JSON 字符串，结构为 `{"items": [...]}`，由表单编辑器生成 |
| `type` | 新建分支为 `8` |
| `check_setting` | JSON 字符串，包含 `can_anonymous`，使用页面枚举值 |
| `use_anonymous` | `false` |
| `submit_again` | `true` |
| `wwjournal_data` | 对象序列化为 JSON，包含 `entry` |
| `f` | `json` |

`wwjournal_data.entry` 在新建分支包含 `mngreporter`、`reporter`、`templateid` 和 `doc_info`。前两项由页面收件人状态生成，元素形如 `{"vid": <用户VID>}`。代码从普通汇报人中排除已在管理汇报人列表中的 VID。发送到群聊时还可能带 `roomlist`。

`doc_info` 包含 `type=2`、`form_id`、`template_id`。修改已有汇报是另一分支，代码将 type 改为 9，并带 `modify_answer_id`、`journaluuid`，可能使用 globalPadId。今日新建应核对分支状态，避免覆盖历史记录。

## 当前模板的题目

在线读取现有日报的 `body.form.question.items`，得到以下结构。题目 ID 属于当前模板，换模板时重新读取。

| 题目 | question_id | reply_type |
| --- | --- | --- |
| 今日工作 | 1 | 24 |
| 明日计划 | 2 | 24 |
| 其他事项 | 3 | 24 |
| 附件 | 4 | 10 |

现有回答的 `form_reply.items` 中，富文本项包含 `question_id`、`rich_text_reply`、`reply_type`、`qdata_sub_type`、`valid_qdata_sub_type`。其中 `rich_text_reply` 含 `text_reply`。读取到的样本只有已填写的题目，提交时的富文本编码和空题处理仍需用真实请求核实。附件需要单独核对上传及引用流程。

## 建议核对流程

1. 打开日报页面，确认已登录、模板和当前汇报周期。
2. 从页面状态取得 base form ID、template ID、题目定义、收件人 VID，以及页面所需的匿名设置。
3. 在浏览器开发者工具的 Network 中保留日志，填写本人真实日报并正常提交一次。
4. 定位 `POST /formcol/answer_page`，检查 Form Data、查询参数、Content-Type、Cookie 和响应结构。复制请求时先移除 Cookie、sid、ticket 等凭证。
5. 将真实请求与上表对照，确认富文本序列化、必填规则、请求拦截器附加参数及成功标记。
5. 成功后从「我提交的」列表核实对应记录。超时或响应不明时先核查，避免重复提交。

## 登录与安全边界

现有工作台可用 Playwright 辅助登录并在本地私有目录保存会话。列表和详情使用协议读取。提交所需的 Cookie、sid、收件人和模板信息应来自当前授权会话。不要将登录凭证、日报正文或浏览器配置提交到 Git。

## 已验证与待验证

- 已验证页面脚本中的提交路径、新建与修改分支、参数序列化方式。
- 已通过现有登录态读取列表和详情，核对当前模板题目 ID 与回答字段。
- 待验证实际提交时的完整查询参数、富文本请求体、请求拦截器附加字段、服务器成功响应和重复提交规则。
- 未执行正式提交，也未修改工作台的提交功能。
