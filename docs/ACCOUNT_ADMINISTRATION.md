# 账户管理与权限说明 / Account Administration

本文同时作为产品说明、API 约定和运维验收清单。/ This document is both the product specification and the API/operations acceptance checklist.

## 中文

### 1. 账户模型

账户有两个独立维度：

| 维度 | 可选值 | 含义 |
| --- | --- | --- |
| 角色 `role` | `admin` / `user` | 管理后台权限。管理员可查看所有账户和 AI 审计记录；普通账户只能访问自己的账户数据。 |
| 状态 `status` | `active` / `suspended` | 是否允许登录和使用账户。停用不是删除，恢复后仍保留账户。 |

`ai_analysis_enabled` 是第三个独立开关。关闭后，账户仍可排盘、保存排盘记录和查看自己的历史，但不能调用同步或流式 AI 分析接口。管理员仍可查看该账户已有的 AI 分析记录。

### 2. 管理员初始化

在运行服务前设置：

```text
GUANXIANG_ADMIN_EMAIL=应该成为管理员的完整邮箱地址
```

应用初始化数据库时会将该邮箱对应的账户提升为 `admin`。因此，现有账户无需重新注册；首次注册时使用该邮箱也会直接成为管理员。该设置只负责提升匹配账户，不会自动降级已有管理员。

### 3. 管理后台能力

登录管理员账户后，从“我的账户”页面或顶部导航进入“管理员后台”。后台提供：

- 查看所有用户名/邮箱、角色、状态、注册时间、最后登录时间、排盘数量和 AI 记录数量；
- 修改其他账户角色；
- 单独开关其他账户的 AI 分析权限；
- 停用或恢复账户；
- 帮助其他账户设置新密码，并让旧会话立即失效；
- 删除其他账户及其排盘、AI 记录、账户接口配置和登录会话；
- 查看所有账户的 AI 分析审计记录，并删除单条记录。

当前登录管理员不能修改自己的角色或状态，也不能删除自己。系统会阻止删除、降级或停用最后一个启用中的管理员。

### 4. 停用原因与通知页

停用时必须选择原因：

1. 不正当使用账户：`improper_use`
2. 应账号所有者要求：`owner_request`
3. 其他必要原因：`necessary`
4. 管理员手动填写：`custom`（必须填写具体文本，最多 500 个字符）

停用会立即删除该账户的登录会话。之后用正确密码登录会返回 HTTP `403`，响应结构包含：

```json
{
  "detail": {
    "code": "account_suspended",
    "message": "账户已停用",
    "reason_code": "custom",
    "reason_label": "管理员手动填写",
    "reason": "具体停用说明",
    "suspended_at": "2026-08-15T00:00:00+00:00",
    "contact": "ayuegege26@gmail.com"
  }
}
```

前端识别 `account_suspended` 后会跳转到专门的账户停用通知页，展示原因、管理员邮箱和 `mailto:` 联系入口；它不会把停用账户当作普通密码错误处理。

### 5. API 约定

这些接口都要求有效的、启用中的管理员会话：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/admin/users` | 全量账户及统计信息 |
| `PATCH` | `/api/admin/users/{user_id}` | 修改角色、状态、AI 开关和停用原因 |
| `POST` | `/api/admin/users/{user_id}/reset-password` | 设置其他账户的新密码；密码至少 8 位 |
| `DELETE` | `/api/admin/users/{user_id}` | 删除账户及关联数据 |
| `GET` | `/api/admin/ai-analyses?user_id=&limit=` | 查看 AI 审计记录，可按账户筛选 |
| `DELETE` | `/api/admin/ai-analyses/{analysis_id}` | 删除单条 AI 记录 |

普通账户的 AI 关闭响应使用 `403` 和 `detail.code = ai_analysis_disabled`。排盘接口仍然可用。管理员的历史接口 `/api/admin/history` 继续用于查看所有排盘历史；`/api/admin/ai-analyses` 专门返回 AI 记录和账户邮箱。

### 6. 数据删除与安全边界

- 删除账户前会显式删除 AI 记录、排盘历史、账户 AI 接口配置和登录会话；操作不可恢复，生产环境应先备份 SQLite 文件。
- 改密码和停用都会使已有会话失效。
- 账户自定义 API Key 使用 Fernet 加密保存；`GUANXIANG_API_CONFIG_KEY` 必须放在运行环境，不得提交到 Git。
- 页面不会回显 API Key，也不会把 API Key 写入分析请求或审计记录。
- 生产部署应在独立候选端口完成迁移、健康检查和权限验收，再切换 8780 服务。

## English

### 1. Account model

Accounts have two independent dimensions:

| Dimension | Values | Meaning |
| --- | --- | --- |
| `role` | `admin` / `user` | Controls the administration console. Administrators can inspect all accounts and AI audit records; normal users are limited to their own account data. |
| `status` | `active` / `suspended` | Controls whether the account may log in and use account features. Suspension is not deletion and can be reversed. |

`ai_analysis_enabled` is an independent switch. When it is false, the account can still calculate charts, save chart history, and read its own history, but both synchronous and streaming AI-analysis endpoints return `403`. Administrators can still inspect existing AI records.

### 2. Administrator bootstrap

Set the exact administrator email before the service starts:

```text
GUANXIANG_ADMIN_EMAIL=the-full-administrator-email
```

Database initialization always promotes the hard-coded primary administrator `ayuegege26@gmail.com` to `admin`, restores its `active` status, and clears stale suspension data, even when `GUANXIANG_ADMIN_EMAIL` is unset. The case-insensitive unique email identity means there can be only one primary administrator. The primary administrator cannot be demoted, suspended, or deleted through the web UI or API; initialization also restores the protected state if an old database contains incorrect role or suspension data. `GUANXIANG_ADMIN_EMAIL` remains a compatibility bootstrap setting for promoting an additional administrator, but it does not grant role-management authority.

### 3. Console capabilities

After logging in, open **Administrator Console / 管理员后台** from the account page or top navigation. The console can list every account, change roles, toggle AI permission, suspend or reactivate accounts, reset another account's password, delete an account and its owned data, and inspect or delete AI-analysis records.

Only the primary administrator `ayuegege26@gmail.com` may change any account's `role`, including promoting another account to `admin` or changing another administrator back to `user`; other administrators do not see a role editor at all. Other administrators may manage status, AI access, password resets, deletion and audit records for other accounts, except that no administrator other than the primary administrator may reset the primary administrator's password. Any role-change request—including a request targeting themselves—is rejected by the API. No administrator can suspend their own account. The primary administrator cannot be suspended or deleted, and the API also protects the last active administrator from deletion, demotion, or suspension.

### 4. Suspension reasons and notice page

Suspension requires one reason code: `improper_use`, `owner_request`, `necessary`, or `custom`. The `custom` option requires administrator text, up to 500 characters.

Suspension invalidates existing sessions. A later login with the correct password returns HTTP `403` with `detail.code = account_suspended`, the reason code/label/text, the timestamp, and the administrator contact `ayuegege26@gmail.com`. The frontend routes this response to a dedicated notice page and provides a `mailto:` link rather than presenting it as an ordinary password error. For `custom`, the notice page displays only the administrator-entered reason text; it does not repeat the manual-entry label.

### 5. Username login and remembered devices

Registration accepts an optional 2–32 character username. An authenticated account can edit or clear it from the account page through `PATCH /api/account/profile`. The login identifier field accepts either the email address or the username. The **Remember this device** option creates a persistent HttpOnly session cookie; when it is cleared, the browser receives a session cookie with a shorter server-side lifetime.

### 6. API contract

The administration endpoints are:

- `GET /api/admin/users`
- `PATCH /api/admin/users/{user_id}`
- `PATCH /api/account/profile`
- `POST /api/admin/users/{user_id}/reset-password`
- `DELETE /api/admin/users/{user_id}`
- `GET /api/admin/ai-analyses?user_id=&limit=`
- `DELETE /api/admin/ai-analyses/{analysis_id}`

Normal users receive `detail.code = ai_analysis_disabled` when their AI permission is closed; chart calculation remains available. `/api/admin/history` remains the all-history endpoint, while `/api/admin/ai-analyses` is the account-level AI audit endpoint.

### 7. Data and security boundary

Account deletion explicitly removes AI records, chart history, provider configuration, and sessions. Back up the SQLite database before production deletion. User-supplied provider keys are Fernet-encrypted with `GUANXIANG_API_CONFIG_KEY`; secrets, runtime databases, cookies, and browser profiles must remain outside Git.
