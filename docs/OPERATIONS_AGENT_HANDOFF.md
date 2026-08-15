# 观象平台运维 Agent 交接清单

本清单是 `docs/OPERATIONS.md` 的执行索引，供接手部署、更新和故障处理的运维人员或 agent 使用。完整命令与背景以运维手册为准；任何不确定情况先停止写入操作，再运行只读检查。

开发机可用 `scripts/make_release_bundle.py` 生成不含密钥、运行时历史和模型缓存的发布包。导入 NAS 前先核对 `RELEASE-MANIFEST.json` 中的数据库哈希与快照哈希；发布包只用于更新 `app/` 和候选数据库，不能覆盖 NAS 的 `runtime.env`、`runtime-data/`、`embedding.env` 或 `runtime-model-cache/`。

## 1. 服务目标

对外服务是 `guanxiang-bazi`，默认端口为 `8780`。NAS 重启、Docker 重启、容器异常退出或容器意外删除后，服务应在无需人工启动的情况下恢复。实现链路如下：

```text
NAS 开机
  -> Docker enabled
  -> guanxiang-bazi-bootstrap.service
  -> docker compose up -d --no-build
  -> 容器 healthcheck
  -> guanxiang-bazi-watchdog.timer（每分钟）
  -> 缺失/停止：Compose 重建；unhealthy：重启
```

Docker 的 `unless-stopped` 是第一层恢复；开机 bootstrap 和每分钟 watchdog 是兜底。三层都已配置才可认为部署完成。

## 2. 目录与所有权

以 NAS 根目录 `/vol2/projects/guanxiang-bazi` 为例，实际路径不同必须在命令中整体替换：

| 路径 | 内容 | 可由发布覆盖 |
|---|---|---|
| `app/` | 源码、镜像构建文件、前端产物、运维脚本 | 可以，但先构建和验证候选版本 |
| `runtime-data/observatory.db` | 正在使用的 SQLite 数据库 | 不可以；先备份，再以候选库替换 |
| `runtime.env` | DeepSeek 地址、模型、密钥和主服务配置 | 不可以；仅授权人员编辑，权限 `600` |
| `embedding.env` | 可选语义检索服务的模型配置 | 不可以；不放 DeepSeek 密钥 |
| `runtime-model-cache/` | 本地语义模型缓存 | 不可以；断电恢复时保留 |
| `ops/` | 开机恢复、巡检和验收脚本 | 随 `app/` 发布后重新安装 recovery service |

不得把 `runtime-data/`、`runtime.env`、`embedding.env`、模型缓存或 `*.bak` 数据库同步进 Git、发布包或日志。任何命令都不得回显 API 密钥。

## 3. 每次操作前后

操作前：进入 `app/`，运行 `sudo bash ops/verify-recovery.sh`。如果失败，先收集 `docker ps -a`、`docker logs --tail 100 guanxiang-bazi` 和 systemd 日志，不删除生产数据库或正式容器。

操作后：再次运行同一验收命令。必须看到主容器 `running`、重启策略 `unless-stopped`、`/api/health` 返回成功；启用了 `GUANXIANG_SEMANTIC_ENABLED=true` 时还要检查嵌入容器为 `healthy`。

## 4. 操作入口

| 任务 | 做法 | 完成标准 |
|---|---|---|
| 首次部署/更换 NAS | `sudo bash ops/install-systemd-recovery.sh /实际/app/路径` | Docker、bootstrap、watchdog timer 都为 `enabled` |
| 修改 DeepSeek 配置 | 仅编辑 NAS 根目录 `runtime.env`，然后 `docker compose up -d --force-recreate` | 流式分析可连接，密钥未出现在输出 |
| 发布代码或前端 | 建候选镜像、用临时数据目录及 `8781` 验证，再切换正式标签 | 首页、图盘、AI 流式接口和健康接口均通过 |
| 普通重启 | `sudo docker restart guanxiang-bazi` | 验收脚本全部 `OK` |
| 更新语义资料 | 只在候选 SQLite 库重建并验证，再原子替换生产数据库 | 原数据库备份保留，可回滚 |
| 服务失联 | 先查 `verify-recovery.sh`、容器日志和 systemd 日志 | 找到缺失配置、数据或镜像原因后恢复 |

完整的候选发布、回滚、语义服务与故障处理命令见 `docs/OPERATIONS.md` 第 4 至 8 节。不要用“重建空数据库”替代数据恢复。

## 5. 自动恢复验收

首次上线、系统更新或更换 `app/` 后，在维护窗口做一次演练：

1. 运行 `sudo systemctl is-enabled docker guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.timer`，结果必须都是 `enabled`。
2. 重启 Docker，等待服务恢复，检查 `curl -fsS http://127.0.0.1:8780/api/health`。
3. 删除测试目标 `sudo docker rm -f guanxiang-bazi`，等待最多 70 秒；watchdog 应用 Compose 重建容器。
4. 运行 `sudo bash ops/verify-recovery.sh`，全部项目必须为 `OK`。
5. 在可控维护窗口执行一次真实 NAS 重启或厂商认可的断电恢复演练，并记录日期、镜像标签、数据库备份路径和结果。

若 NAS 没有 systemd，必须在 NAS 任务计划程序中设置两个 root 任务：开机延迟 90 秒执行 `container-watchdog.sh`，以及每一分钟执行同一脚本。保存后仍必须执行上述演练。

## 6. 升级和回滚纪律

发布之前先备份 `runtime-data/observatory.db`，保留当前镜像标签。候选容器使用另一个端口和临时数据目录验证，候选失败时不影响正式容器。切换正式版本后重新执行 recovery installer，让系统读取新版本 `ops/` 文件。

回滚只切换已验收的旧镜像标签并保留数据库备份；不要执行 Docker 清理命令或删除运行时目录来“腾空间”，除非已明确核对目标且完成备份。每次变更应记录操作者、时间、版本标签、数据库备份路径、健康检查结果和回滚标签。
