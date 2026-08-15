# 历史记录与账户

`chart_history` 永久保留排盘输入、结果、创建时间和归属；当前版本没有自动过期清理。

- 未登录时，服务设置私有 `guanxiang_guest` HttpOnly Cookie。访客记录以其哈希归属，只有携带同一 Cookie 的浏览器可经 `/api/history` 查询；记录仍保留在服务器，但不会被其他访客列出。
- 注册/登录后，新生成记录写入 `users.id`；`/api/history` 只返回当前账户自己的记录。
- 管理员访问 `/api/admin/history` 时可以查看所有记录，包括账户 ID、账户邮箱（如有）、访客标识和 UTC 时间戳。首个管理员由进程环境 `GUANXIANG_ADMIN_EMAIL` 指定，匹配邮箱在注册时获得 `admin` 角色。

账户使用 PBKDF2-SHA256 存储密码校验值，Web 会话使用 HttpOnly Cookie 和服务器端哈希会话表；生产 HTTPS 部署应设置 `GUANXIANG_COOKIE_SECURE=true`。

访客记录不会在注册时自动迁移到账户，这是有意保留的身份边界。若以后需要迁移，应增加一次性、明确确认的归属转换流程。
