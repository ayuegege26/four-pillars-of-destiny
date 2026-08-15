# 观象 · 传统历法与民俗文化研究平台

这是一个面向传统历法、八字与后续紫微斗数扩展的第一阶段工程。产品定位是“把复杂排盘讲清楚”的文化研究与娱乐体验：确定性计算由规则引擎完成，AI 只根据结构化命盘和用户问题进行自主说明；可追溯资料由用户在独立的原文参考区域查看，不会自动送入 AI。

## 当前交付

- `api/`：FastAPI API、SQLite 数据访问和 `lunar-python` 八字计算适配层。
- `web/`：React + Vite 响应式前端，采用“现代东方书卷 × 历法档案”视觉方向。
- `data/raw/`：下载的香港天文台年度公历/农历对照表、开源项目许可证/说明元数据、结构化术语资料，以及可追溯的《滴天髓》公开文本快照。
- `data/observatory.db`：由导入脚本生成的本地 SQLite 数据库，包含官方年度快照和 1901–2100 年派生覆盖（共 74,144 条日期记录；不纳入 Git，可随时重建）。
- `docs/`：架构、数据来源、内容路线和验收记录。
- `data/raw/school_profiles.json`、`knowledge_rules.json`：流派档案和带来源/审核状态的规则卡；八字与风水资料分域保存。

当前排盘体验默认面向不懂命理的用户：先显示输入确认、四柱和通俗术语说明，十二长生、藏干关系、旬空、辅助柱、完整 12 段大运和逐年序列放在“技术字段”中按需展开。输入支持公历、农历与闰月；出生时辰不清楚时可勾选“出生时辰未知”，系统保留前三柱并列出 12 个时辰候选，不把 00:00 当作真实时间；真太阳时可在内置地点目录命中经度后进行透明的近似校正。

AI 已按“直接模型分析”接入：排盘完成后，只把固定的 `chart.json` 和用户问题发送给 DeepSeek；流派档案、规则卡、古籍正文和向量检索片段都不会自动注入请求。模型据确定性命盘字段自主形成判断，并返回依据、不确定性和限制；`/api/ai/analyze/stream` 使用 SSE 把可见回答实时交给页面。古籍全文检索是另一条独立服务，先返回带出处的参考片段，不能替代 AI 自主判断。访客的历史记录只会被当前浏览器的访客身份查看；登录后可查看账户下的所有后续记录；管理员可查看所有记录及账户 ID 和时间戳。详细契约见 [AI_INTEGRATION.md](docs/AI_INTEGRATION.md)、[REFERENCE_RETRIEVAL.md](docs/REFERENCE_RETRIEVAL.md) 与 [HISTORY_AND_AUTH.md](docs/HISTORY_AND_AUTH.md)。

## 快速开始（Windows PowerShell）

```powershell
# 1. 下载来源快照（可重复执行，会更新 data/raw/source-manifest.json）
python scripts/download_sources.py

# 2. 创建虚拟环境并安装 API 依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api\requirements.txt

# 3. 建库并导入数据
.\.venv\Scripts\python.exe scripts\seed_db.py

# 4. 启动 API（另开一个终端）
$env:DEEPSEEK_API_KEY = '你的 DeepSeek 密钥' # 仅需要 AI 分析时设置
.\.venv\Scripts\python.exe -m uvicorn api.app:app --reload --port 8000

# 5. 启动前端（另开一个终端）
cd web
npm.cmd install
npm.cmd run dev
```

```powershell
# 也可以下载并索引首批公开古籍（不需要 DeepSeek 密钥）
.\.venv\Scripts\python.exe scripts\ingest_classics.py
.\.venv\Scripts\python.exe scripts\index_references.py
```

打开 <http://localhost:5173>。API 文档在 <http://localhost:8000/docs>。

完成前端构建后，也可以只启动 API：

```powershell
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

此时 <http://localhost:8000> 会由 FastAPI 直接提供 `web/dist`，而 `/docs` 仍是 API 文档。

## NAS 部署与运维

NAS 生产部署、开机自动恢复、日常检查、升级、配置变更、回滚及故障处理见 [运维手册](docs/OPERATIONS.md)。除 Docker 的 `unless-stopped` 重启策略外，生产环境还应安装 `ops/install-systemd-recovery.sh`：它会在 NAS 开机后恢复 Compose 服务，并每分钟处理丢失或连续健康检查失败的容器。发布或 NAS 重启后执行 `sudo bash ops/verify-recovery.sh`，全部显示 `OK` 才算验收完成。运行时数据库与密钥必须存放在镜像外的持久化目录中；不要把 `runtime.env` 或任何 API 密钥提交到仓库。

## 验收命令

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe scripts/verify_project.py
npm.cmd --prefix web run build
```

真实语义向量验收（需要本地模型缓存；不会调用 DeepSeek）：

```powershell
$env:LOCAL_VECTOR_EMBEDDING_MODEL = 'BAAI/bge-small-zh-v1.5'
$env:LOCAL_VECTOR_EMBEDDING_MODEL_PATH = (Resolve-Path '.model-cache\bge-small-zh-v1.5').Path
.venv\Scripts\python.exe scripts\verify_semantic_references.py --query '自坐 十二长生'
```

输出中的 `embedding_model`、原文链接和 `separate_from_ai_analysis=true` 应同时存在。

`verify_project.py` 会检查下载快照哈希、1901–2100 覆盖、官方与派生农历月日交叉校验、年份边界口径、确定性示例四柱、公历/农历等价样本、香港真太阳时校正、完整 12 段大运、子时/时区警告和前端构建产物。AI/历史/古籍检索功能另有接口与真实模型验收记录。

## 核心边界

页面和 API 都会显示：本项目用于传统历法与民俗文化的研究、学习和娱乐；排盘与 AI 辅助解读不构成医疗、法律、投资、婚恋、职业或其他现实决策建议。不同流派的规则可能不同，结果必须带算法版本和来源说明。真太阳时目前采用经度、当时 UTC 偏移和均时差公式的近似值，不替代历史地理/时区专家复核；神煞目前按明确登记的 `common-v3` 规则计算，并在每项结果中说明实际取法，不代表所有流派，也不作现实预测。
