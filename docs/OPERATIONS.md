# 观象平台运维手册

本文面向负责部署、升级和故障处理的运维人员或自动化 agent。生产环境示例均以 NAS 上的 `/vol2/projects/guanxiang-bazi` 为准。本文中的命令不会要求运维人员理解命理规则；只需按环境、数据、镜像和服务四个边界执行即可。

## 0. 运维人员执行顺序

每次操作先确认当前目录为 `app/`，并先运行只读检查：`sudo bash ops/verify-recovery.sh`。没有通过时，先按第 8 节查明原因，禁止直接删除数据库或运行中的正式容器。

| 场景 | 只需执行的操作 | 完成标准 |
|---|---|---|
| 首次部署 | 第 2 节安装恢复服务，再执行第 7 节演练 | 验收脚本全部 `OK` |
| 修改页面、规则或 API | 第 4 节候选验证与发布 | 首页、健康接口、图盘和流式 AI 均可用 |
| 修改 AI 地址、模型或密钥 | 编辑 NAS 根目录 `runtime.env`，按第 5 节重建 | 主服务健康，流式分析可返回内容 |
| 重启单个服务 | 按第 6 节安全重启 | 健康接口为 200，验收脚本全部 `OK` |
| NAS 重启或意外断电 | 不需要人工启动；开机后运行验收脚本 | Docker、bootstrap、watchdog 均为 enabled，服务健康 |
| 古籍或向量索引更新 | 在候选库重建并验证后才提升 | 原线上数据库始终可回退 |

所有命令中的 `/vol2/projects/guanxiang-bazi` 都应替换为实际 NAS 根目录；若根目录不是此路径，首次安装恢复服务时必须传入实际 `app/` 路径。密钥文件和持久数据库不属于源码发布内容，任何同步、升级或回滚都不得覆盖它们。

## 1. 运行结构

```text
/vol2/projects/guanxiang-bazi/
  app/              项目源码、Dockerfile、docker-compose.yml、ops/
  runtime-data/     持久化 SQLite 数据库和运行态文件，不放进镜像
  runtime.env       DeepSeek 等运行时配置，权限 600，不提交 Git
  releases/         可选：上传包和历史镜像构建记录
```

当前生产容器：`guanxiang-bazi`，监听 NAS 的 `8780` 端口。Docker 数据根目录由 NAS 管理；应用数据必须继续使用 `/vol2/projects/guanxiang-bazi/runtime-data:/app/data` 挂载。

应用由 FastAPI 提供 API 和已构建的 React 页面。图盘计算在 `api/charting.py`，AI 请求在 `api/ai.py`，参考文献索引在 `api/retrieval.py`，数据库初始化脚本在 `scripts/`。`ops/` 只服务于 NAS 运维：`container-watchdog.sh` 是自愈检查脚本，`ops/systemd/` 是系统服务定义，二者不进入应用镜像。

### 项目修改定位

| 需要修改的内容 | 主要位置 | 发布前必须执行 |
|---|---|---|
| 排盘规则、API 或数据库访问 | `api/`、`tests/` | 单元测试、`scripts/verify_project.py` |
| 页面、输入和展示 | `web/src/` | `npm.cmd --prefix web run build` |
| 古籍资料和索引 | `data/raw/`、`scripts/ingest_classics.py`、`scripts/index_references.py` | 在候选数据库验证来源、索引和检索 |
| AI 服务地址、模型、密钥 | NAS 的 `runtime.env` | 权限 600、重建容器、发起一次流式分析 |
| 自动恢复与容器参数 | `docker-compose.yml`、`ops/` | 安装恢复服务并执行第 7 节演练 |

`runtime-data/`、`runtime.env` 和任何 `*.bak` 均是生产资产，不属于发布包的可替换源码。agent 执行同步时必须明确排除它们。

## 2. 自动恢复保证

以下是上线验收要求。恢复资产已经在项目内完成静态校验；由于当前没有 NAS 的远程终端，是否已安装到目标 NAS、以及实际断电后的恢复结果，必须由运维人员按第 7 节演练确认后记录：

- Docker system service：必须为 `enabled` 且 `active`，因此 NAS 开机后会先启动 Docker。
- 容器重启策略：`unless-stopped`。掉电、Docker 重启或容器异常退出后会自动拉起。
- 健康检查：镜像和 Compose 均检查 `GET /api/health`；连续失败会标记为 `unhealthy`。
- 开机引导：`guanxiang-bazi-bootstrap.service` 在 Docker 和网络就绪后执行 `docker compose up -d --no-build`，即使容器被误删也会按已部署的 Compose 文件重建。
- 运行中自愈：`guanxiang-bazi-watchdog.timer` 每分钟检查容器；容器不存在或未运行时重建，`unhealthy` 时重启。健康检查只用于状态判定，真正的恢复由该定时器执行。
- 语义检索可选服务：当 `GUANXIANG_SEMANTIC_ENABLED=true` 时，嵌入服务也纳入同一巡检。它被删除、退出或变为 `unhealthy` 后，巡检会按 `semantic` profile 恢复或重启；未启用时不会启动它。
- 数据和密钥在容器外：重建或升级容器不会删除 `runtime-data` 和 `runtime.env`。

恢复脚本会显式传入 `GUANXIANG_DATA_DIR=/vol2/projects/guanxiang-bazi/runtime-data` 与 `GUANXIANG_RUNTIME_ENV=/vol2/projects/guanxiang-bazi/runtime.env`。这是必要的：`docker-compose.yml` 中的相对默认值只供本机开发，不能用于生产开机恢复；否则可能启动到一个空数据库目录。脚本还会在启动前确认 `runtime-data/observatory.db` 存在；挂载路径错误或数据库缺失时会留下明确的 systemd 日志，而不会创建空目录并伪装成已恢复。

首次部署、NAS 系统升级或替换 `app/` 后，必须安装或复核恢复服务。这个方案要求 NAS 使用 systemd 和 Docker Compose v2：

```bash
cd /vol2/projects/guanxiang-bazi/app
sudo bash ops/install-systemd-recovery.sh
sudo systemctl is-enabled docker guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.timer
sudo systemctl status guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.timer --no-pager
sudo bash ops/verify-recovery.sh
```

上述脚本只安装服务定义、启用服务并启动容器；不迁移数据库、不读取或输出 API 密钥。安装脚本会以实际传入的 `app` 路径生成 systemd 配置，例如 `sudo bash ops/install-systemd-recovery.sh /volume1/projects/guanxiang-bazi/app`，不要手工修改 `/etc/systemd/system/guanxiang-*.service`。开机脚本只会使用本机已有镜像，绝不会拉取或构建镜像，避免 NAS 启动时因镜像仓库或网络故障卡住。`ops/verify-recovery.sh` 是只读验收脚本，检查持久数据库、运行配置、重启策略、开机服务和健康接口，且不显示密钥。若 NAS 不使用 systemd 或 Docker 服务名称不是 `docker.service`，不能直接套用安装脚本，须由 NAS 管理员按本节的等价行为配置开机任务和每分钟任务后再验证。

### 非 systemd NAS（例如任务计划程序）

如果 NAS 的 Docker 套件不允许安装 systemd unit，在 NAS 的任务计划程序中建立两个“以 root 身份运行”的任务：

1. **开机任务**：触发器选择“开机后”，延迟 90 秒；命令为
   `bash /vol2/projects/guanxiang-bazi/app/ops/container-watchdog.sh`。
2. **定时任务**：每 1 分钟执行同一命令。

任务的工作目录设为 `/vol2/projects/guanxiang-bazi/app`，并确认任务启用“开机执行”和“记录输出”。脚本会使用固定的 `/vol2/projects/guanxiang-bazi/runtime-data`、`runtime.env` 和 `8780` 端口；不要在任务中改成开发机相对路径。保存后先手动执行一次，再按第 7 节验证容器删除恢复。

## 3. 日常检查

```bash
cd /vol2/projects/guanxiang-bazi
sudo docker ps --filter name=guanxiang-bazi
sudo docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' guanxiang-bazi
curl -fsS http://127.0.0.1:8780/api/health
sudo docker logs --tail 100 guanxiang-bazi
```

对外访问地址为 `http://NAS地址:8780/`；API 文档为 `/docs`。每次发布、修改配置、重启 NAS 后均执行 `sudo bash ops/verify-recovery.sh`，其全部输出应为 `OK`。健康接口失败时，先看容器状态和日志，再检查 `runtime-data/observatory.db` 是否存在及磁盘空间。

## 4. 修改、接入和发布

1. 在开发机修改代码并运行测试：

   ```powershell
   .venv\Scripts\python.exe -m unittest discover -s tests -v
   .venv\Scripts\python.exe scripts\verify_project.py
   npm.cmd --prefix web run build
   ```

2. 将源码同步到 NAS 的 `app/`，不要覆盖 `runtime-data/`、`runtime.env` 或任何数据库备份。同步后先检查 `web/dist/` 存在，因为镜像使用预构建前端，不在 NAS 上下载 Node 依赖。
3. 备份数据库和当前镜像标签：

   ```bash
   cd /vol2/projects/guanxiang-bazi
   sudo cp runtime-data/observatory.db runtime-data/observatory.db.$(date +%Y%m%d%H%M%S).bak
   sudo docker image inspect guanxiang-bazi:stable >/dev/null
   ```

4. 使用唯一版本标签构建，例如 `20260812-research2`。先以临时数据目录和 `8781` 端口验证候选容器，再切换正式服务；构建成功后才更新 `stable`：

   ```bash
   sudo docker build -t guanxiang-bazi:20260812-research2 app
   sudo mkdir -p runtime-candidate-data
   sudo cp runtime-data/observatory.db runtime-candidate-data/observatory.db
   sudo docker run -d --rm --name guanxiang-bazi-candidate \
     --env-file runtime.env -e GUANXIANG_DB=/app/data/observatory.db \
     -p 8781:8780 -v /vol2/projects/guanxiang-bazi/runtime-candidate-data:/app/data \
     guanxiang-bazi:20260812-research2
   sleep 25
   curl -fsS http://127.0.0.1:8781/api/health
   sudo docker rm -f guanxiang-bazi-candidate
   sudo docker tag guanxiang-bazi:20260812-research2 guanxiang-bazi:stable
   sudo docker rm -f guanxiang-bazi 2>/dev/null || true
   sudo docker run -d --name guanxiang-bazi --restart unless-stopped \
     --env-file runtime.env -e GUANXIANG_DB=/app/data/observatory.db \
     -p 8780:8780 -v /vol2/projects/guanxiang-bazi/runtime-data:/app/data \
     guanxiang-bazi:stable
   ```

   Compose 等价方式（推荐长期使用）：

   ```bash
   cd /vol2/projects/guanxiang-bazi/app
   sudo GUANXIANG_IMAGE_TAG=20260812-research2 \
     GUANXIANG_DATA_DIR=../runtime-data \
     GUANXIANG_RUNTIME_ENV=../runtime.env \
     docker compose up -d --build
   ```

   发布后重新安装恢复服务，使 NAS 读取当前版本的 `ops/`：

   ```bash
   cd /vol2/projects/guanxiang-bazi/app
   sudo bash ops/install-systemd-recovery.sh
   ```

5. 发布后验证健康接口、首页、图盘和 AI 流式接口；确认日志没有启动异常后再清理旧镜像。候选验证失败时不得移除正式容器。

   最低发布验收命令：

   ```bash
   sudo docker inspect --format '{{.HostConfig.RestartPolicy.Name}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' guanxiang-bazi
   curl -fsS http://127.0.0.1:8780/api/health
   curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8780/
   sudo docker logs --tail 100 guanxiang-bazi
   ```

   预期重启策略为 `unless-stopped`，健康状态为 `healthy`，健康接口返回 `"ok": true`，首页状态码为 `200`。若已启用语义检索，还须看到 `guanxiang-bazi-embedding` 为 `running`、`healthy`，并执行 `sudo bash ops/verify-recovery.sh`。恢复服务安装后再执行第 7 节演练，二者都通过才算完成上线。

## 5. 修改 API 配置

编辑 NAS 上的 `runtime.env`，只保留变量名和值，不把密钥写入源码、镜像或文档：

```text
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
DEEPSEEK_API_KEY=（实际密钥）
```

保存后执行：

```bash
sudo chmod 600 /vol2/projects/guanxiang-bazi/runtime.env
cd /vol2/projects/guanxiang-bazi/app
sudo GUANXIANG_DATA_DIR=../runtime-data \
  GUANXIANG_RUNTIME_ENV=../runtime.env \
  docker compose up -d --force-recreate
```

不要把 `DEEPSEEK_API_KEY` 复制到终端输出、工单、Git 或日志中。

## 6. 重启、回滚和索引

安全重启：`sudo docker restart guanxiang-bazi`。配置或镜像变更使用 `docker compose up -d --force-recreate`。

回滚时启动上一个版本标签，并保留数据库备份：

```bash
sudo docker rm -f guanxiang-bazi
sudo docker run -d --name guanxiang-bazi --restart unless-stopped \
  --env-file /vol2/projects/guanxiang-bazi/runtime.env \
  -p 8780:8780 -v /vol2/projects/guanxiang-bazi/runtime-data:/app/data \
  guanxiang-bazi:20260812-research
```

古籍重新入库前先确认来源许可，再在临时副本上运行 `scripts/ingest_classics.py` 和 `scripts/index_references.py`，通过验证后再替换 `runtime-data/observatory.db`。索引失败不能影响已有线上数据库。

### 真实语义向量索引

古籍检索与 DeepSeek 分析是两个独立服务。不可把 `DEEPSEEK_API_KEY` 用作向量密钥，也不可把检索结果自动拼进 AI 分析请求。

生产镜像默认不安装大型嵌入模型。推荐在独立索引机或候选容器中生成候选 SQLite 数据库，再替换经过验证的 `runtime-data/observatory.db`。`ops/rebuild-semantic-reference-index.sh` 会始终创建候选库，拒绝把 `hash-fallback-384` 或不完整语料提升为生产数据。当前正式验收线为 228 篇页面级文档、4,512 个片段（八字 120、扩展星命 65、历法术数 43），模型必须是 `BAAI/bge-small-zh-v1.5`：

```bash
# 仅索引机：安装一次本地模型依赖并准备模型缓存
python -m pip install -r api/requirements-embeddings.txt
export LOCAL_VECTOR_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
python scripts/seed_db.py --database runtime-candidate-data/observatory.db
python scripts/index_references.py --database runtime-candidate-data/observatory.db --embedder local

# 受控脚本：只写 runtime-candidate-data，不会改动线上数据库。
# local 模式仅读取 ../embedding.env 的模型设置与持久模型缓存；
# 不读取 DeepSeek 配置。索引机必须已安装 requirements-embeddings.txt。
sudo GUANXIANG_REFERENCE_EMBEDDER=local \
  bash ops/rebuild-semantic-reference-index.sh /vol2/projects/guanxiang-bazi/app

# 验收：索引模型必须不再是 hash-fallback-384
curl -fsS http://127.0.0.1:8781/api/references/status
curl -fsS 'http://127.0.0.1:8781/api/references/search?q=%E4%BA%94%E8%A1%8C&mode=vector&limit=3'
```

也可以在 `runtime.env` 里设置独立的 `VECTOR_EMBEDDING_BASE_URL`、`VECTOR_EMBEDDING_MODEL`、`VECTOR_EMBEDDING_API_KEY`，再运行 `--embedder remote`。无论使用本地还是远程方案，**模型名称变更后必须完整重建索引**；接口会拒绝新查询模型与旧索引向量混用。

### 本地语义服务常驻运行

若希望 NAS 在每次重启后持续提供已建立的本地语义检索，不把大型模型装进主 API 容器，在 `runtime.env` 配置：

```text
VECTOR_EMBEDDING_BASE_URL=http://guanxiang-embedding:8081/v1
VECTOR_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
VECTOR_EMBEDDING_API_KEY=internal-reference-service
LOCAL_VECTOR_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
GUANXIANG_SEMANTIC_ENABLED=true
GUANXIANG_MODEL_CACHE_DIR=../runtime-model-cache
```

从 `embedding.env.example` 创建 NAS 根目录下的 `embedding.env`，只填写嵌入模型设置。当前生产库的验收线为 228 篇页面级文档、4,512 个片段（八字 120、扩展星命 65、历法术数 43），并且模型必须是 `BAAI/bge-small-zh-v1.5`：

```text
LOCAL_VECTOR_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5
LOCAL_VECTOR_EMBEDDING_DEVICE=cpu
LOCAL_VECTOR_EMBEDDING_BATCH_SIZE=128
```

如果索引机从可信镜像预先下载了模型、但不能直连 Hugging Face，可额外设置 `LOCAL_VECTOR_EMBEDDING_MODEL_PATH` 指向该目录；`LOCAL_VECTOR_EMBEDDING_MODEL` 仍必须保留 `BAAI/bge-small-zh-v1.5`，确保数据库中的模型身份与 NAS 查询配置一致。该路径只是本机文件位置，不得写入正式索引身份。

`embedding.env` 不得放入 DeepSeek 或主服务密钥；嵌入容器只读取该文件。主服务的 `runtime.env` 保留 `LOCAL_VECTOR_EMBEDDING_MODEL`，仅用于让查询模型名与已建立索引进行兼容性核验。

`LOCAL_VECTOR_EMBEDDING_BATCH_SIZE` 只影响重建和查询时单次送入本地模型的文本数量，不改变模型、来源或排序口径。内存不足时将其调低为 `32` 或 `64` 后重新执行候选库重建；不要通过降低文本数量来跳过语料。

### NAS 首次 CPU 依赖准备

语义容器只在 CPU 上运行。若 NAS 对 `download.pytorch.org` 连接不稳定，不要让 Docker 构建反复直接下载 PyTorch；先将经校验的 Linux CPU wheel 放进**候选**应用目录，再构建。以下示例使用可访问的镜像源，文件名、Python 版本和 SHA-256 必须与当前发布版本一致：

```bash
ROOT=/vol2/projects/guanxiang-bazi
STAGE="$ROOT/staging-20260813-semantic"
mkdir -p "$STAGE/wheels"
curl -fL --retry 6 --retry-all-errors --connect-timeout 20 --max-time 1800 \
  -o "$STAGE/wheels/torch-2.13.0+cpu-cp312-cp312-manylinux_2_28_x86_64.whl" \
  "https://mirrors.aliyun.com/pytorch-wheels/cpu/torch-2.13.0%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl"
printf '%s  %s\n' \
  '4ca4a9394b0c771238a4f73590fdbbc4debad85ed0fa63d026ae1b085da7d6e2' \
  "$STAGE/wheels/torch-2.13.0+cpu-cp312-cp312-manylinux_2_28_x86_64.whl" | sha256sum -c -
```

`wheels/` 是仅供镜像构建的发布输入，不是运行时数据卷，也不得放入 `runtime.env`。若使用镜像站构建，可额外传入 `PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/`；它只影响构建期 Python 依赖下载，不包含业务密钥。生产发布前必须在候选端口完成健康和语义检索验收。

然后以语义配置启动两个容器：

```bash
cd /vol2/projects/guanxiang-bazi/app
sudo GUANXIANG_DATA_DIR=../runtime-data \
  GUANXIANG_RUNTIME_ENV=../runtime.env \
  GUANXIANG_EMBEDDING_ENV=../embedding.env \
  GUANXIANG_MODEL_CACHE_DIR=../runtime-model-cache \
  docker compose --profile semantic up -d --build
```

`guanxiang-embedding` 仅在 Docker 内网监听，不开放 NAS 端口，也不接收或使用 DeepSeek 密钥。首次启动会下载模型到 `runtime-model-cache`，随后 NAS 重启会复用该缓存。重新构建完候选语义库后，确认 `GET /api/references/status` 的 `semantic_search_ready` 为 `true`，并确认检索结果的 `embedding_model` 是 `BAAI/bge-small-zh-v1.5`，再将候选数据库提升到 `runtime-data/observatory.db`。

## 7. 开机恢复演练

在维护窗口执行：

```bash
sudo docker inspect guanxiang-bazi --format '{{.HostConfig.RestartPolicy.Name}}'
sudo systemctl is-enabled docker guanxiang-bazi-bootstrap.service guanxiang-bazi-watchdog.timer
sudo systemctl restart docker
sleep 20
sudo docker ps --filter name=guanxiang-bazi
curl -fsS http://127.0.0.1:8780/api/health
sudo systemctl list-timers guanxiang-bazi-watchdog.timer --no-pager
sudo bash ops/verify-recovery.sh
```

预期：三个服务均为 `enabled`，容器重新出现且 `/api/health` 返回 `"ok": true`，巡检脚本全部为 `OK`。为验证“容器丢失也恢复”，可在维护窗口执行 `sudo docker rm -f guanxiang-bazi`，等待最多 70 秒，再检查容器和健康接口；watchdog 会用 Compose 重建它。真实 NAS 断电恢复仍应在可控维护窗口验证一次；若 NAS 厂商的 Docker 套件覆盖了 systemd 行为，应在套件设置中启用“开机启动”，并把同一检查脚本配置为开机任务和每分钟任务。

若已启用语义检索，再单独演练一次 `sudo docker rm -f guanxiang-bazi-embedding`。最多等待 70 秒后，`docker ps --filter name=guanxiang-bazi-embedding` 应重新出现，`sudo bash ops/verify-recovery.sh` 应全部通过。不要在演练中删除 `runtime-data/`、`runtime.env` 或 `runtime-model-cache/`；这些目录才是断电后必须保留的生产资产。

## 8. 故障速查

| 现象 | 处理 |
|---|---|
| 容器未运行 | `docker ps -a`、`docker logs guanxiang-bazi`；确认镜像、`runtime.env` 和 `runtime-data/observatory.db` 均存在 |
| `unhealthy` | `curl /api/health`，检查数据库、磁盘和迁移日志 |
| 首页 200 但 API 503 | 检查 `/app/data/observatory.db` 挂载和权限 |
| AI 请求失败 | 仅检查变量是否存在、网络和 DeepSeek 返回状态；不要打印密钥 |
| 更新后异常 | 停止新容器，按第 6 节切换历史标签，保留失败日志 |
| 重启后没有自动恢复 | 检查 Docker、bootstrap、watchdog timer 是否均为 `enabled`，查看 `journalctl -u guanxiang-bazi-bootstrap -u guanxiang-bazi-watchdog --since '-30 min'`，然后执行第 7 节 |

任何发布都应记录：版本标签、源码提交、数据库备份路径、验证时间和回滚标签。

## 9. 交接给运维 agent

交接、换人或交给自动化 agent 前，先提供本项目的 `docs/OPERATIONS_AGENT_HANDOFF.md`。该清单将目录职责、禁止覆盖的生产资产、常见操作的唯一入口、验收标准和需要人工确认的边界集中列出。

agent 不应猜测 NAS 路径、手工修改已生成的 systemd unit，或以删除 `runtime-data/` 的方式解决启动问题。它应先运行只读验收脚本，再读取容器与 systemd 日志；任何会替换数据库、密钥、镜像标签或端口的动作，都必须先建立备份并记录变更。
