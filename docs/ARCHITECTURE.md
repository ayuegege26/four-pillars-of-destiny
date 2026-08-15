# 第一阶段技术架构

## 设计原则

1. 排盘计算必须是确定性的，AI 不参与四柱、节气或大运的推导。
2. 每份上游资料保存来源、许可证、下载时间、路径和 SHA-256。
3. 流派和历法边界是数据字段，不藏在提示词里。
4. 排盘计算本身是确定性的；生成后的输入与结果会作为私有历史保存，访客记录仅能由同一浏览器身份查看，登录后仅归当前账户。删除、导出与分享策略仍需单独完善。

```mermaid
flowchart LR
  U["出生日期、时间、地点"] --> A["FastAPI 输入校验"]
  A --> E["lunar-python 1.4.8"]
  E --> J["统一 chart.json"]
  D["SQLite 来源与术语库"] --> W["React 研究界面"]
  J --> W
  J --> R["独立古籍检索 / 向量索引"]
  J --> L["AI 自主分析"]
  R -. 用户单独查看 .-> W
  L --> W
```

## 目录

```text
api/                    FastAPI、SQLite 访问和排盘适配层
data/raw/               可重放的来源快照与项目整理 JSON
data/observatory.db     生成的 SQLite 数据库（可重建，不提交）
docs/                   架构、来源、内容路线与验收记录
scripts/                下载、建库和验收脚本
web/                    React + Vite 前端
```

## 数据库

| 表 | 作用 |
|---|---|
| `source_documents` | 来源、许可证、本地快照和哈希 |
| `terms` | 术语、别名、类别、体系、定义、解释边界与来源 |
| `solar_terms` | 二十四节气基础索引 |
| `calendar_rows` | 官方年度快照与 1901–2100 派生覆盖；按 `source_id` 并存 |
| `content_tracks` | 可被前端直接读取的内容路线 |
| `chart_examples` | 仅保存虚构示例 |
| `chart_history` | 私有排盘历史：输入、结构化结果、创建时间和归属 |
| `ai_analyses` | 与历史记录关联的模型、分析契约、输出和用量；不保存流派权重 |
| `reference_documents` | 许可、来源、哈希和清洗后的古籍文档 |
| `reference_chunks` | 文档分段、嵌入向量和嵌入模型标识 |

`calendar_rows.year_boundary` 明确区分 `lunar_new_year` 与 `li_chun`。同一天因年份边界口径不同而出现两个干支年时，API 返回两份来源记录，不静默合并。

## API

- `GET /api/health`：数据库健康与记录数。
- `GET /api/overview`：首页统计、来源、内容路线和虚构示例盘。
- `GET /api/terms`：术语搜索及体系/类别过滤。
- `GET /api/solar-terms`：二十四节气索引。
- `GET /api/sources`：完整来源登记册。
- `GET /api/calendar/{YYYY-MM-DD}`：并列返回不同来源/年份边界口径。
- `POST /api/chart`：公历四柱与结构字段计算。
- `GET /api/references/status`：古籍索引数量、许可链路和嵌入模型状态。
- `GET /api/references/search?q=...&mode=hybrid`：独立返回带出处的词语/向量参考片段。
- `POST /api/ai/analyze/stream`：DeepSeek SSE 分析；检索服务不会替 AI 生成结论。

## 当前边界与后续工作

- 农历输入、有限地点的真太阳时近似校正、历史账户和独立古籍检索已经接入；全球地点、历史行政区划/夏令时和天文级节气交叉验证仍未完成。
- 神煞目前是登记并可复算的 `common-v3` 基准规则，不代表所有流派的统一全表；流派化规则和专家审核仍需后续完成。
- 紫微斗数引擎、合盘、案例分享、课程，以及账户记录的删除/导出/分享策略仍未开放。
- 公开古籍采用白名单、候选快照、来源审计和版本化向量索引流程。参考站的解释性内容和授权不明 iframe 不进入资料库。
