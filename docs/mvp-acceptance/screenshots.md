# MVP 截图索引

共 50 张 Chromium 截图，均为本次验收生成。 [验收结论与复现步骤](README.md)

| 场景 | 截图 |
| --- | --- |
| 登录与会话 | [登录页](screenshots/01-login.png) · [登录后首页](screenshots/02-signed-in.png) · [错误凭据](screenshots/03-invalid-credentials.png) · [退出后的登录页](screenshots/04-signed-out.png) |
| 用户与管理员 | [新建用户](screenshots/05-user-created.png) · [设置新密码](screenshots/06-password-reset.png) · [停用](screenshots/07-disabled.png) · [停用后无法登录](screenshots/08-disabled-login.png) · [恢复账号](screenshots/09-reenabled.png) · [任命管理员](screenshots/10-appointed.png) · [撤职](screenshots/11-dismissed.png) |
| 工作区成员 | [创建工作区](screenshots/12-workspace-created.png) · [添加成员](screenshots/13-workspace-members.png) · [用户看到自己的工作区](screenshots/14-member-workspaces.png) · [工作区重名拒绝](screenshots/15-duplicate-workspace.png) · [无工作区空态](screenshots/16-no-workspaces.png) |
| 文档发布与维护 | [填写发布表单](screenshots/17-markdown-compose.png) · [Markdown 发布成功](screenshots/18-markdown-published.png) · [同工作区用户阅读](screenshots/19-colleague-reading.png) · [管理员修改署名](screenshots/20-admin-edit.png) · [删除确认](screenshots/21-delete-confirm.png) · [删除后的文档链接](screenshots/22-deleted.png) · [旧版 Word 拒绝](screenshots/23-unsupported-doc.png) · [PDF 详情](screenshots/24-pdf-uploaded.png) · [替换时拒绝旧版 Word](screenshots/25-replacement-refused.png) · [扫描件不可搜索](screenshots/26-no-text.png) · [上传文档删除后](screenshots/27-upload-deleted.png) |
| 私有对话 | [带引用的回答](screenshots/28-answer-citation.png) · [引用打开具体文档](screenshots/29-cited-document.png) · [无来源拒答](screenshots/30-refusal.png) · [他人对话不可用](screenshots/31-private-conversation.png) · [追问](screenshots/32-followup.png) · [失权后历史仍在](screenshots/33-history-retained.png) · [失权引用不可打开](screenshots/34-source-unavailable.png) |
| 工作区变更 | [改名](screenshots/35-workspace-renamed.png) · [删除空工作区](screenshots/36-workspace-deleted.png) · [拒绝删除有文档的工作区](screenshots/37-populated-workspace-refused.png) |
| 兼容端点实测 | [DOCX 回答](screenshots/compatible-answer-handbook.docx.png) · [PDF 回答](screenshots/compatible-answer-handbook.pdf.png) · [DOCX 发布](screenshots/compatible-published-handbook.docx.png) · [PDF 发布](screenshots/compatible-published-handbook.pdf.png) · [无来源拒答](screenshots/compatible-refusal.png) |
| 分页缺陷复现 | [用户列表仅 100 条](screenshots/issue-pagination-users.png) · [成员管理只加载 100 条](screenshots/issue-pagination-members.png) · [工作区列表仅 100 条](screenshots/issue-pagination-workspaces.png) |
| 离线上传检索 | [DOCX 回答](screenshots/offline-answer-handbook.docx.png) · [PDF 回答](screenshots/offline-answer-handbook.pdf.png) · [DOCX 发布](screenshots/offline-published-handbook.docx.png) · [PDF 发布](screenshots/offline-published-handbook.pdf.png) · [无来源拒答](screenshots/offline-refusal.png) |

## 缺陷截图

用户管理末页只显示共 100 条，实际 API 返回 103 个账号。

![用户管理末页显示 100 条](screenshots/issue-pagination-users.png)

## 问答截图

兼容端点根据上传的 DOCX 回答差旅收据提交时限，并给出原文档引用。

![回答三十天并引用 handbook.docx](screenshots/compatible-answer-handbook.docx.png)
