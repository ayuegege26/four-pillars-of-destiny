# 数据来源与使用边界

下载由 `python scripts/download_sources.py` 完成。脚本生成 `data/raw/source-manifest.json`，其中记录下载时间、字节数、媒体类型和 SHA-256。

## 当前下载内容

| 来源 | 本地内容 | 当前用途 | 授权/风险 |
|---|---|---|---|
| 香港天文台 DATA.GOV.HK | 2024、2025、2026 年公历/农历 CSV | 官方年度回归基准，共 1,096 天 | 适用香港特别行政区政府开放数据条款 |
| `hungtcs/traditional-chinese-calendar-database` | 1901–2100 gzip JSON，共 73,048 天；README、LICENSE | 完整日期覆盖与回归候选 | 仓库 MIT；底层资料仍遵守 HKO 条款；维护者明确提示转换结果未逐条校验 |
| `6tail/lunar-python` | README、LICENSE；PyPI 依赖固定为 1.4.8 | 一期确定性历法和八字计算 | MIT |
| IANA 时区数据库（`tzdata`） | PyPI 依赖固定为 2026.3 | Windows 上解析 IANA 时区及出生时 UTC 偏移 | 公共领域；升级时重新跑海外/历史边界样本 |
| `SylarLong/iztro` | README、LICENSE | 二期紫微候选引擎 | MIT；接入前固定流派配置 |
| `Renhuai123/ziwei-doushu` | README、LICENSE | 二期算法/知识结构研究 | 代码 MIT；大数据集和古籍内容需逐项复核附加要求 |
| 项目整理术语 | `terms.json`、`terms_atoms.json`、`solar_terms.json` | 62 条结构化术语、二十四节气索引与前端内容模板 | 项目原创整理；尚未完成专家审核 |
| Wikisource 命理与历法术数古籍白名单 | `data/raw/classics/wikisource-classics.jsonl` | 当前 228 篇页面级快照、4,512 个可检索片段：120 篇八字资料、65 篇扩展星命资料，以及 43 篇历法术数资料。八字域含《三命通会（四库全书本）》12 卷与《钦定古今图书集成·星命部》中明确题作《三命通会》的第 593–628 卷汇编版本；后者按一个可追溯版本来源计，不伪装成多个独立作者来源。各分区必须由用户显式选择，默认仅检索八字资料；一页书名与正文不一致的页面已被拒收并保留审计备份 | 原典为公版；Wikisource 转录按页面许可 CC BY-SA 4.0，发布时保留署名、链接和许可 |

## 两套“干支年”口径不会被合并

官方年度 CSV 的干支年/生肖随农历新年切换；完整派生数据库的相同字段在立春切换。2024–2026 的农历月日可以用于交叉校验，但两套干支年字段在“立春与农历新年之间”的差异是口径差异，不应被当作普通数据错误。

数据库通过以下字段保留该区别：

```text
year_boundary = lunar_new_year  # HKO 年度 CSV
year_boundary = li_chun         # 1901–2100 派生数据库
```

八字 API 的年/月柱由 `lunar-python` 的节气规则计算，不直接复制任意 CSV 的干支年字段。

## 地点与真太阳时边界

当前内置 9 个地点档案（香港、北京、沈阳、上海、台北、新加坡、珀斯、伦敦、洛杉矶），只保存公开的近似经纬度与 IANA 时区名。真太阳时校正使用出生日的时区偏移、地点经度和均时差近似公式；API 会同时返回民用时间、计算时间、校正分钟数和是否成功应用。它是可复现的第一版工程口径，不是完整的历史地名、经纬度或夏令时考证服务。

## 数据升级流程

1. 重新运行下载脚本。
2. 审阅 `source-manifest.json` 的哈希变化。
3. 检查 README、LICENSE 和数据条款是否变化。
4. 运行 `python scripts/seed_db.py` 重建/更新数据库。
5. 运行 `python scripts/verify_project.py`。
6. 对节气、子时、闰月和海外时区样本做人工复核后才发布。

## 古籍参考与向量检索

古籍检索是独立于 `/api/ai/analyze` 的资料服务。`scripts/ingest_classics.py` 只从项目允许的公开来源下载原始快照，保留页面标题、修订时间、原文哈希、清洗文本和许可；`scripts/sanitize_classics_snapshot.py` 先拒收已知书名/正文错配，`scripts/index_references.py` 再按段落写入 `reference_documents` 与 `reference_chunks`。当前正式快照有 228 篇文档、4,512 个片段，按 `bazi`、`xingming` 与 `calendar` 分区；默认仅查询 `bazi`，不会把星命或历法术数语料伪装为八字原文。

新增公开书目先进入候选快照和候选数据库。《珞琭子三命消息赋注（四库全书本）》卷上、卷下已于 2026 年 8 月 13 日以同一 `BAAI/bge-small-zh-v1.5` 模型完成候选索引、来源/分区/数量/检索回归后提升；《珞琭子赋注（四库全书本）》卷上、卷下已于 2026 年 8 月 14 日完成同样审计后提升。每次提升前的正式库均保留带时间戳的 SQLite 备份，供回退与审计。

项目脚本仍支持 `hash-fallback-384` 作为离线测试基线，但正式库当前使用 `BAAI/bge-small-zh-v1.5`，不能把哈希基线称作语义模型。部署真实向量模型时，可设置独立的 `VECTOR_EMBEDDING_BASE_URL`、`VECTOR_EMBEDDING_MODEL` 和 `VECTOR_EMBEDDING_API_KEY`，用 `--embedder remote` 重建索引；也可在独立索引机安装 `api/requirements-embeddings.txt` 并配置 `LOCAL_VECTOR_EMBEDDING_MODEL`，用 `--embedder local` 重建。这两套配置均与 DeepSeek 分析密钥分开。`GET /api/references/search` 只返回带出处的片段，不自动改写成命理结论；配置模型与库内索引模型不一致时会拒绝混算。

问真/pcBZ 页面和其古籍 iframe 仅作产品能力对照，未纳入自动抓取白名单；第三方页面的摘录授权不明时不进入语料库。

古籍扩库不是站点级爬取。每一部新书都需记录书名、明确卷页、原文状态、Wikisource 修订时间、页面许可和正文哈希；遇到来源限流时停止本轮请求，等待后续维护窗口重试。这样可持续扩展资料库，同时不会把未核验或无法追溯的内容混进语义索引。
