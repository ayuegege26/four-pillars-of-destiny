# 古籍参考检索

古籍检索与 AI 命盘分析是两条不同的路径：检索服务负责从已登记、可复核的来源中找原文片段；AI 分析服务拿到确定性的命盘 JSON 后自主形成判断，资料只作为可采纳、比较或不采纳的参考。

## 八字参考储备目标

资料库的目标不是把项目做成泛用藏书馆，也不是用单一原文替代分析。它应当为八字问题提供足够厚的“参考储备”：围绕日主、月令、十神/副星、十二长生/星运、自坐、空亡、纳音和神煞等确定字段，通常能够返回多本书或多个版本的原文片段供读者横向对照。

盘面“古籍参考”默认返回最多 8 段原文。选择顺序是：先补足尚未覆盖的确定字段，再优先不同来源书目或版本，最后才补同一来源的其他卷页；同一页面最多取一段。响应会返回本次段落数、来源/版本数和直接覆盖字段，缺少直接证据的字段会明确显示为未覆盖。此策略只组织参考阅读，不生成命理结论，也不把任何片段自动送入 DeepSeek。

## 当前白名单语料

- 八字命理资料：Wikisource《滴天髓》（页面 `01`–`42`）、《穷通宝鉴》、《神峰通考》、《命理正宗》、《三命通会》分卷与《三命通会（四库全书本）》十二卷（版本独立保留）、《渊海子平》、《五行精纪》、《珞琭子三命消息赋注》、《珞琭子赋注（四库全书本）》、《五行大义》五卷、《李虚中命书》和《星命溯源》分卷。
- 扩展星命资料：《玉照定真经（四库全书本）》《星命总括（四库全书本）》《演禽通纂》上下卷、《星学大成》公开分卷、《玉管照神局》上中下卷，以及《钦定古今图书集成·博物汇编·艺术典·星命部》中未提升的 28 页。该汇编的第 593–613、615–616、618–628 卷共 34 页明确题作《三命通会》，已作为汇编版本进入八字域；其余星命页默认不混入八字检索，可在页面选择“扩展星命”或“全部资料”。
- 历法术数资料：《协纪辨方书（四库全书本）》卷 `01`–`36`、《通书述解（四库全书本）》卷上、卷下、《御定星历考原（四库全书本）》已核验卷 `1`、`3`、`4`、`5`，以及《历象汇编·庶征典·星变部》公开渲染正文。其中含干支、纳音、历法、星历、二十八宿、星变与神煞等历史材料；默认八字检索不会混入这些资料，须选择“历法术数”或“全部资料”。

候选资料与正式资料必须分开：`wikisource-classics-candidate-20260813-luolu-siku.jsonl` 已保留《珞琭子三命消息赋注（四库全书本）》卷上、卷下两个已核验公开页面；`wikisource-classics-candidate-20260814-public-bazi.jsonl` 曾用于核验新增页面，但其中包含一篇不属于八字主资料域的医书，不能提升为正式语料；后续候选应使用 `wikisource-classics-candidate-20260814-luolu-fuzhu-full.jsonl`，只收录《珞琭子赋注（四库全书本）》卷上、卷下的完整公开正文。候选文件不代表已上线语料；索引模型不是正式库的 `BAAI/bge-small-zh-v1.5` 时，不能用哈希索引替换或混入正式库。
- 快照：`data/raw/classics/wikisource-classics.jsonl`
- 索引：SQLite `reference_documents` / `reference_chunks`
- 许可：明代原典为公版；Wikisource 转录按页面许可 CC BY-SA 4.0
- 当前正式规模：228 篇页面级文档、4,512 个片段（八字 120 篇、扩展星命 65 篇、历法术数 43 篇）；索引模型为 `BAAI/bge-small-zh-v1.5`。其中《钦定古今图书集成·星命部》明确题作《三命通会》的第 593–628 卷已作为可追溯的汇编版本提升至八字检索，保留其原页面链接、许可和正文哈希，不计作多个独立作者来源。候选快照仍用于后续新增页面审阅；每个结果保留 Wikisource 页面链接，且这条检索链路不参与 DeepSeek 分析请求。
- 资料边界审计：原快照曾包含一页标题为《三命指迷赋》的页面，但正文首题为《星命总括卷上》，与页面书名不一致。该页已从正式快照和索引移除，原始快照及数据库备份仍保留以便复核；采集器和索引器均有拒收规则，不能再次误收。
- 参考站 pcBZ 的古籍 iframe 未自动抓取，原因是第三方摘录的授权范围无法确认

## 重放流程

```powershell
.venv\Scripts\python.exe scripts\ingest_classics.py
.venv\Scripts\python.exe scripts\index_references.py
```

默认索引使用 `hash-fallback-384`，用于离线测试和可重放验收。它不是语义模型，也不应单独宣称“理解”古文。接入自有 OpenAI-compatible 向量服务时，先设置独立的 `VECTOR_EMBEDDING_BASE_URL`、`VECTOR_EMBEDDING_MODEL`、`VECTOR_EMBEDDING_API_KEY`，再执行：

```powershell
.venv\Scripts\python.exe scripts\index_references.py --embedder remote
```

也可以在 NAS 或独立索引机上使用本地模型。这个依赖不包含在生产 API 镜像中，避免应用启动时下载大型模型：

```powershell
.venv\Scripts\python.exe -m pip install -r api\requirements-embeddings.txt
$env:LOCAL_VECTOR_EMBEDDING_MODEL = 'BAAI/bge-small-zh-v1.5'
.venv\Scripts\python.exe scripts\index_references.py --embedder local
```

NAS 需要在线查询本地语义索引时，可启用 Compose 的 `semantic` profile。该 profile 会启动独立的 `guanxiang-embedding` 容器并缓存 `BAAI/bge-small-zh-v1.5`；主 API 用内部地址 `http://guanxiang-embedding:8081/v1` 查询它。完整配置和重启流程见 `docs/OPERATIONS.md`，它与 DeepSeek 分析服务没有共享密钥或请求路径。

若索引机无法直连 Hugging Face，但已从可信镜像下载并核验了同一模型文件，可保留 `LOCAL_VECTOR_EMBEDDING_MODEL=BAAI/bge-small-zh-v1.5`，另设 `LOCAL_VECTOR_EMBEDDING_MODEL_PATH` 指向该本地目录。路径只决定从哪里读取文件；写入索引和对外校验的模型身份仍是 `BAAI/bge-small-zh-v1.5`，不得把机器路径当作另一种模型。

首次运行会下载模型；在隔离 NAS 上应先于维护窗口把模型下载到索引机缓存，再离线重建候选数据库。`LOCAL_VECTOR_EMBEDDING_MODEL` 与 `DEEPSEEK_API_KEY` 无关，绝不复用分析模型密钥。

`GET /api/references/status` 的 `semantic_search_ready` 只有在索引中的模型与当前配置模型一致、且不是 `hash-fallback-384` 时才会是 `true`。模型不一致时，向量或综合检索会拒绝混算并要求重建索引。

真实语义检索可用以下只读命令验收。它直接加载本地 `BAAI/bge-small-zh-v1.5`，只查询 `reference_chunks`，不会请求 DeepSeek：

```powershell
$env:LOCAL_VECTOR_EMBEDDING_MODEL = 'BAAI/bge-small-zh-v1.5'
$env:LOCAL_VECTOR_EMBEDDING_MODEL_PATH = (Resolve-Path '.model-cache\bge-small-zh-v1.5').Path
.venv\Scripts\python.exe scripts\verify_semantic_references.py --query '自坐 十二长生'
```

验收输出必须包含真实模型名、带 `source_url` 的原文结果和 `separate_from_ai_analysis=true`。若只使用默认 `hash-fallback-384`，只能称为离线词/哈希基线，不能称为语义检索。

## API

```text
GET /api/references/status
GET /api/references/search?q=月令&mode=hybrid&system=bazi&limit=8
GET /api/references/search?q=干支&mode=hybrid&system=calendar&limit=8
```

响应中的 `source_url`、`license`、`title`、`ordinal` 和 `snippet` 必须原样保留到前端或 AI 的参考记录中。检索分数只用于排序，不是命理评分；返回片段也不是结论。

古籍正文按来源原样保存，检索时才对查询和词法匹配文本做繁体转简体处理。因此用户输入简体词可以命中繁体原文，返回的书名、原文片段和哈希仍保持来源页面的原始写法；转换结果在服务内缓存，纯向量检索不会执行此转换。向量索引与 DeepSeek 分析请求不受这一处理影响。

采集器只下载代码内 `CLASSIC_SOURCES` 白名单中的公开页面，保留页面修订时间和正文 SHA-256，并对分页来源设置页面上限。不得把参考站 pcBZ 的 iframe 摘录、付费内容或授权不明站点直接写入该库；新增书目时，先确认原典状态和转录页面许可，再添加白名单条目。基础快照既可为无 BOM UTF-8，也兼容 Windows 工具产生的 UTF-8 BOM，确保候选语料可重复建立。

新增书目前，先用 `scripts/check_classic_candidates.py` 对明确的卷页做低频核验。该脚本遇到上游 `429` 会退避并报告未核验项；未确认有正文的页面、全览转引页和缺卷都不得为了凑齐书目而写入白名单。盘面页的“原文参考”会把日主、月令、五行、四柱副星、星运、自坐、纳音、空亡和神煞等确定字段组成透明查询，并限制每本书只返回一个片段，防止单一长篇文献占满结果；这些片段仍不会自动进入 AI 分析请求。

扩展星命资料中可能夹有四柱内容时，先运行候选审计，而不是把整套书切换为八字资料：

```powershell
.venv\Scripts\python.exe scripts\audit_xingming_bazi_candidates.py
```

审计会在 `data/raw/classics/xingming-bazi-candidate-audit.json` 保留每页命中的确定字段、来源链接和排除理由。报告中的 `review` 只表示“值得人工检查”，不表示已进入默认八字检索。只有逐页复核后，才可用明确的 `external_id` 写出新的**候选**快照并在候选 SQLite 数据库中重新建立向量索引；不得覆盖正式快照或把整本混合星命书自动提升。

对于需要批量比较的研究阶段，可生成独立的八字储备快照：

```powershell
.venv\Scripts\python.exe scripts\build_bazi_reserve_snapshot.py
```

它会保留当前正式八字页，并在混合资料中要求已核验的正文篇章身份；一般混合资料还需“日干/月支/十神/格局/用神等强信号”。当前《钦定古今图书集成·星命部》中明确题作《三命通会》的第 593–628 卷为连续、已核验的整套正文，因此保留其纳音等专门章节，不以一般词频阈值误删；单凭“天元、纳音、干支”等共用词的其他星盘页仍会被排除。输出的 `wikisource-classics-bazi-reserve.jsonl` 只用于候选数据库和向量搜索回归；即使自动筛中，也不会改写正式快照、默认检索范围或 DeepSeek 请求。

候选通过正文抽检、字段覆盖和独立向量库验收后，使用 `scripts/promote_bazi_reserve_snapshot.py` 生成新的完整正式快照，再以同一 `BAAI/bge-small-zh-v1.5` 模型在**候选数据库**重建索引。脚本会拒绝正文哈希或来源链接不一致的页面，且只改变检索分区，不改原文、来源信息或 AI 分析边界。

字段覆盖审计可重复运行，输出每个字段是否有明确的原文直接命中；“没有命中”不会被语义相似度或 AI 补成结论：

```powershell
.venv\Scripts\python.exe scripts\audit_reference_fields.py
```
