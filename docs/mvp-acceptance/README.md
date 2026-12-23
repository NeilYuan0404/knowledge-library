# Knowledge Library MVP 验收报告

**验收版本** `d26c19e` · **日期** 2026-12-18 · **结论** 暂缓签收

发现一项可复现的管理界面分页缺陷，影响用户、工作区与成员管理。生产 OpenAI 端点和正式语料的重建索引、阈值验证仍待完成。验收以 GitHub #9 的 63 条用户故事及 #11–#23 的专项标准为准。浏览器验证在本地 Chromium 中进行，数据库使用独立 PostgreSQL 18 和 pgvector，截图中的账号与资料均为测试数据。 [MVP 总需求 #9](https://github.com/NeilYuan0404/knowledge-library/issues/9) · [生产模型 ADR](../adr/0003-openai-for-embeddings-and-answers.md)

## 验收结果

| #9 用户故事 | 结论 | 核对结果与截图 |
| --- | --- | --- |
| 1–8 登录与访问 | 常规流程通过，8 受分页影响 | 邮箱密码登录、错误提示、刷新保持会话、退出与路由保护、停用后既有会话失效、无工作区时可登录、禁用自助注册和邮件找回、管理员重设密码后旧密码失效。 [登录](screenshots/01-login.png) · [登录错误](screenshots/03-invalid-credentials.png) · [退出](screenshots/04-signed-out.png) · [空状态](screenshots/16-no-workspaces.png) · [密码重设](screenshots/06-password-reset.png) |
| 9–17 用户与管理员 | 常规流程和不变量通过，10–12、14–15 受分页影响 | 创建账号、首次启动创建管理员、停用和恢复、任免管理员、禁止自停用或自撤职，且并发操作不会移除最后一名有效管理员。重新启用保留成员关系，已有文档保留。 [创建](screenshots/05-user-created.png) · [停用](screenshots/07-disabled.png) · [停用后登录被拒](screenshots/08-disabled-login.png) · [恢复](screenshots/09-reenabled.png) · [任命](screenshots/10-appointed.png) · [撤职](screenshots/11-dismissed.png) |
| 18–26 工作区 | 常规流程通过，19–21、25 受分页影响 | 新建、改名、重名拒绝、添加及移除成员、一人加入多个工作区、用户仅看到自己的工作区、移除成员保留文档、空工作区可删、有文档时拒绝删除。 [创建](screenshots/12-workspace-created.png) · [成员管理](screenshots/13-workspace-members.png) · [用户侧](screenshots/14-member-workspaces.png) · [重名](screenshots/15-duplicate-workspace.png) · [改名](screenshots/35-workspace-renamed.png) · [删除](screenshots/36-workspace-deleted.png) · [删除拒绝](screenshots/37-populated-workspace-refused.png) |
| 27–36 发布文档 | 通过 | Markdown、PDF、DOCX 发布即时生效，允许文档标题重复，其他同工作区用户可以读取并看到发布者。普通用户及管理员只可向本人所属工作区发布。格式伪装、旧版 `.doc` 和超限文件被拒绝。 [Markdown 表单](screenshots/17-markdown-compose.png) · [发布结果](screenshots/18-markdown-published.png) · [同事阅读](screenshots/19-colleague-reading.png) · [PDF](screenshots/24-pdf-uploaded.png) · [DOCX](screenshots/offline-published-handbook.docx.png) · [格式提示](screenshots/23-unsupported-doc.png) |
| 37–50 阅读与维护 | 通过 | 列表与直达链接执行权限检查。Markdown 完整渲染、上传原文件逐字节校验、作者维护、同事只读、移除作者成员资格后撤销读写权限、管理员跨工作区维护并保留作者、文档不可移动。替换失败保留旧文件，删除前确认。 [管理员改文档](screenshots/20-admin-edit.png) · [删除确认](screenshots/21-delete-confirm.png) · [删除后](screenshots/22-deleted.png) · [替换被拒](screenshots/25-replacement-refused.png) · [上传文档删除](screenshots/27-upload-deleted.png) |
| 51–56 提问、检索、引用与拒答 | 通过，生产模型另验 | Markdown、PDF、DOCX 可检索并引用。测试验证先按权限过滤再检索、管理员跨工作区检索、同标题引用指向具体文档、无证据时拒答且无引用、供应商失败时不存回答。 [引用](screenshots/28-answer-citation.png) · [引用打开](screenshots/29-cited-document.png) · [拒答](screenshots/30-refusal.png) · [PDF 问答](screenshots/compatible-answer-handbook.pdf.png) · [DOCX 问答](screenshots/compatible-answer-handbook.docx.png) |
| 57–61 追问、历史与隐私 | 通过，生产模型另验 | 追问使用此前对话并可重新打开。其他用户以及管理员无法读他人对话。文档改名、删除或权限收回后保留历史和引用标题，失权来源不再用于新回答。 [私有对话](screenshots/31-private-conversation.png) · [追问](screenshots/32-followup.png) · [保留历史](screenshots/33-history-retained.png) · [来源不可访问](screenshots/34-source-unavailable.png) |
| 62 阅读和引用隐私 | 应用层通过，部署日志见备注 | 文档读取处理器没有写入用户阅读记录。会话引用仅向所有者开放，API 测试覆盖。默认代理和本地服务器仍启用访问日志，日志可记下来源地址与含文档 ID 的路径。本次未验证生产日志的启用状态、保留期和可访问人员。 |
| 63 导入格式扩展 | 代码核对通过 | 后端通过 `UploadFormat` 注册识别与文本提取逻辑，PDF、DOCX 使用同一文档存储和权限流程。 [格式注册](../../backend/app/upload_formats.py) |

### 子任务补充核对

| 专项承诺 | 结果 |
| --- | --- |
| [#11](https://github.com/NeilYuan0404/knowledge-library/issues/11) 和 [#12](https://github.com/NeilYuan0404/knowledge-library/issues/12) 账号入口与迁移 | 全新库迁移并创建首位管理员。另用旧 schema 插入历史账号后升级到 head，检查 UUID、姓名、启用状态、管理员权限和密码摘要均保留，邮箱按迁移规则转小写。会话期限 8 天已记录。用运行中的 OpenAPI 重新生成 TypeScript 客户端，输出与仓库中的版本一致。 |
| [#13](https://github.com/NeilYuan0404/knowledge-library/issues/13) 管理员保护 | 并发任免和停用、执行途中失权、用户越权拒绝以及重复邮箱的后端回归通过。 |
| [#14](https://github.com/NeilYuan0404/knowledge-library/issues/14) 工作区和成员 | API 与小规模界面流程通过，超过 100 条的管理界面缺陷见下文。 |
| [#15](https://github.com/NeilYuan0404/knowledge-library/issues/15) 至 [#18](https://github.com/NeilYuan0404/knowledge-library/issues/18) 文档 | 通过。包括 Markdown 安全渲染、原文件文件名和 MIME、上传和替换大小限制、文档列表不返回二进制内容、替换和删除权限。 |
| [#19](https://github.com/NeilYuan0404/knowledge-library/issues/19) 索引 | 发布、编辑、替换和删除与索引一致，供应商失败不留下部分更新。对历史合成文档运行索引命令，首次重建 1 篇，第二次重建 0 篇。切换到 Gemini 兼容模型后再次观察到 1 → 0。 |
| [#20](https://github.com/NeilYuan0404/knowledge-library/issues/20) 至 [#22](https://github.com/NeilYuan0404/knowledge-library/issues/22) 私有对话与上传检索 | 通过离线功能验收。损坏、需密码 PDF 拒绝并说明原因。扫描 PDF 可打开并标注不可搜索。 [扫描 PDF](screenshots/26-no-text.png) |
| [#23](https://github.com/NeilYuan0404/knowledge-library/issues/23) 生产模型 | 配置校验通过，缺模型选择或密钥时启动报错。Gemini 兼容端点实测通过。ADR 指定的 OpenAI 公网端点及正式语料待验。 |

## 已确认缺陷

### 管理列表只加载前 100 条

**影响**：超过 100 名用户或 100 个工作区时，较旧条目超出管理界面可操作范围。单个工作区超过 100 名成员时，管理员也可能无法移除未显示的成员。

| 复现页面 | 复现步骤与实际结果 | 预期 |
| --- | --- | --- |
| Users | 准备 103 个账号。以管理员登录，进入 Users，点击最末页。页脚显示 `Showing 91 to 100 of 100 entries`，下一页按钮禁用。相同管理员访问 `/api/v1/users/?skip=100&limit=100` 还有 3 条。 [截图](screenshots/issue-pagination-users.png) | 可以浏览并重设密码、停用、恢复或任免全部账号。 |
| Workspaces | 准备 102 个工作区。进入 Workspaces 并点击最末页。页脚显示只有 100 条，下一页不可用。API 在偏移量 100 后还有 2 条。 [截图](screenshots/issue-pagination-workspaces.png) | 可以浏览、改名、删除及管理全部工作区的成员。 |
| Manage Users | 在一个工作区加入 101 名用户，再打开 Manage Users。界面只渲染 100 名成员，找不到第 101 名成员的 Remove 按钮，并显示 `Every User already belongs`。成员 API 在偏移量 100 后仍能返回该用户，组织内另有未加入的用户。 [截图](screenshots/issue-pagination-members.png) | 可以添加任意符合条件的用户，并能找到并移除已有的任意成员。 |

三处查询均固定请求 `skip: 0, limit: 100`。管理表格只对这批数据做前端分页，成员面板也只用这批数据计算候选项。 [用户页](../../frontend/src/routes/_layout/users.tsx) · [工作区页](../../frontend/src/routes/_layout/workspaces.tsx) · [成员面板](../../frontend/src/components/Workspaces/WorkspaceUsers.tsx)

## 生产模型验收缺口

ADR 指定 OpenAI 公网端点和 `text-embedding-3-small`、`gpt-5.4-mini`。当前本地凭据对应 Gemini 兼容端点，本次通过该端点使用 `gemini-embedding-001` 与 `gemini-3.5-flash-lite`，仅发送仓库测试样本和合成问题。实际 PDF 回答为八周，DOCX 回答为三十天，两个回答均引用正确文档，无关问题拒答。兼容端点的样本得分验证如下。 [PDF](screenshots/compatible-answer-handbook.pdf.png) · [DOCX](screenshots/compatible-answer-handbook.docx.png) · [拒答](screenshots/compatible-refusal.png)

| 合成问题 | 最高相似度 | 阈值 0.55 |
| --- | ---: | --- |
| 可休几周休假 | 0.841 | 回答并引用 PDF |
| 差旅费用收据应在几天内提交 | 0.795 | 回答并引用 DOCX |
| 1732 年某个午夜的金星表面温度 | 0.462 | 拒答 |

正式签收仍需在 ADR 指定的端点上完成真实调用，使用正式语料重建索引，并基于可答和应拒答的问题校准正式模型的阈值。此次执行使用本地应用和隔离数据库，未操作生产数据或部署。

## 回归与证据

- 后端 `backend/tests` 335 项通过。仓库根应用健康检查 1 项通过。
- 仓库现有 Playwright 回归 68 项通过，包含 1 项登录初始化和 67 项 Chromium 用例。
- 前端 TypeScript 和生产构建通过。Vite 提示入口包经最小化处理后为 763 kB，超过 500 kB 的告警阈值。
- 截图用例 21 项通过。兼容模型端到端 1 项通过。分页复现断言 1 项通过，表示缺陷已按上述步骤复现。
- [截图索引](screenshots.md)
