# 正式环境抓包核对

核对依据为用户提供的 cURL、已保存的周报列表 HTML、页面资源和附件。未向正式环境发起写入，也未取得选择器响应样本。

## 已核实

| 来源 | 观察 |
| --- | --- |
| 用户提供的 LoadData.aspx | 查询自定义选择器。TaskGuid 为 `66decd88-dfa2-4814-9e31-9fa0e1736d6f`，WCFUITaskGuid 为 `88cad3b8-7bca-4fdd-9997-0a5627bf968d`，MenuCode 为 `af4a0039-28af-43fd-8c86-b40ccbd5b65b`。过滤条件为负责人或协同人匹配当前用户，且 IsFinished=1。 |
| 项目工作周报.html | 列表菜单为 `50b86446-9719-4c76-ae36-654fe37d2e3d`，WCFUITaskGuid 为 `55cad3b4-7bca-4fdd-5557-0a5627bf963d`。列表含年份、周、项目编码、项目名称。新增回调是 `InitiateWorkFlow('项目日报','')`。 |
| 已粘贴的文本.txt | LoadService.aspx 的实际提交为工作流 TaskGuid `CRM.CustomizedWCFUI.ServiceFactory.WorkFlow.WorkFlow_CommonWorkFlow_Process.LoadDataGrid`，FormEvent=0。WorkFlowType 为项目日报，WorkFlowGUID 为 `6c110924-b2ce-498a-954f-c27d3373ec92`，WorkFlowInstanceID=0，IsInitiateWorkFlowInstance=true。 |
| 提交表单 | 步骤为发起人，动作发起流程，下一步骤项目经理，WorkFlowAction=SubmitWorkFlow，DisableSystemConditionJump=false，IsCallWorkFlowProcessRouting=true。 |
| 主表 | HtmlControlFormPostDataObject 的流程主表包含项目日报主表_AgencyID、DepartmentID、填报日期、填报人、年份、周、项目经理GUID，字段均带主表前缀。 |
| 子表 | CommonChildDataTable 下为工时日报管理，以行 UUID 为键。HtmlControlFormPostDataObject 同时包含这些行。包括项目编码、项目名称、项目经理、项目经理GUID、日期、工作内容、工时、WBSCode、节点、成本工时、工时单价、工时成本、附件等，字段前缀为工时日报。两处成本工时值存在差异，不能假定两份对象完全相同。 |

## 尚未核实

- 用户已确认周报通过项目日报流程生成。
- 周报对应的真实发起页、流程 GUID、主子表字段、路由、必填规则和成功响应尚无对应提交样本。现有日报 GUID 不能作为周报 GUID 使用。
- 选择器 cURL 只有请求，没有响应。该菜单名称为【自定义】周报选择器，不能证明返回的是项目主数据。列表 ID 是记录 ID，不能当项目 ID。项目 GUID、项目 ID、编码与经理字段应以真实返回值及选择器列映射为准。
- 原请求 pagenum=NaN，脚本使用从 0 开始的分页。SearchKeyword 和 DataList 解析属于待验证假设。周次 ISO 规则亦需核对。

## 当前行为

已按日报抓包构建主表和子表，离线对照确认 POST、主表、明细字段集合与抓包一致。提交前读取当前发起页，核对 GUID、发起人与审批步骤。用户需先查看字段预览并勾选确认。预览令牌仅可使用一次。

重要差异：保存的发起页中项目日报 GUID 为 `dee3205c-3b23-4b20-ab6a-8f4267d93f46`，与提交抓包的 `6c110924-b2ce-498a-954f-c27d3373ec92` 不一致。脚本遇到不一致会停止提交。需在原系统核实两个流程 GUID 对应的业务及正确配置。

项目经理、GUID、WBS、节点和成本字段优先从选择器记录提取，缺失时在全局项目业务字段中填写。必填规则参考保存的发起页。工时默认 8，依据抓包样例，可修改。成本相关数值需按实际业务核对。尚未验证正式平台提交结果或响应格式。
