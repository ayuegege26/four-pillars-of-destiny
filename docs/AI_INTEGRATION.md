# 直接 AI 分析契约

## 运行方式

排盘引擎先生成确定性的 `chart.json`，再由 `POST /api/ai/analyze` 把该历史记录对应的 JSON 交给 DeepSeek。模型不负责排盘，也不得修改四柱、节气、时间校正或大运字段。

调用使用 `https://api.deepseek.com/chat/completions`、模型 `deepseek-v4-flash` 和 JSON mode。服务从进程环境读取 `DEEPSEEK_API_KEY`；密钥不进入 SQLite、前端包、日志、示例数据或仓库。

```powershell
$env:DEEPSEEK_API_KEY = '你的密钥'
$env:DEEPSEEK_MODEL = 'deepseek-v4-flash' # 可选，默认就是这个值
.\.venv\Scripts\python.exe -m uvicorn api.app:app --port 8000
```

## 发送给模型的数据

请求用户消息是以下对象：

```text
contract_version
account_tier / user_question
deterministic_chart       # 完整 chart.json，唯一的计算事实
classical_reference_library # 固定为 not queried；古籍检索由用户另行触发
required_output_schema    # 独立结论、研究立场、直接观察和不确定性
```

AI 分析请求不携带古籍正文、向量检索片段、流派档案或规则卡。模型只读取确定性 `deterministic_chart` 和用户问题，自主形成分析；`GET/POST /api/references/*` 是用户主动打开的独立原文参考服务，不会自动注入模型请求，也不改变排盘事实。

分析完成后，页面可以在同一张命盘下继续提问。后续请求仍发送 `history_id` 对应的确定性命盘，并额外带上 `previous_analysis` 作为上一轮对话上下文；它不是新的计算事实，模型必须继续以 `deterministic_chart` 为准。每一轮请求都会单独保存，便于追踪请求内容和结果。

## 流派与边界

- 资料库仍可按领域保存子平扶抑、调候、格局与用神等研究资料，但它们只在原文参考页面中检索和展示。
- AI 不返回资料库流派权重；如需比较不同传统观点，用户应先查看原文，再在问题中明确告诉 AI 要比较什么。
- 风水为独立资料域。目前没有坐向、建筑与环境输入，因此 `feng_shui_placeholder` 不会参与八字分析，也不会产生伪风水结论。
- 模型输出必须使用中文、保持紧凑，且禁止医疗、法律、投资、婚恋、职业、死亡或灾祸等确定性现实结论。

## Token 档位

| 身份 | 最大输出 token |
| --- | ---: |
| 访客 | 2,000 |
| 注册用户 | 120,000 |

接口会对调用者请求的 `max_tokens` 取所属档位的最小值。输入 token 由服务商单独计费；它并不占上述“最大输出 token”限额。

## 可验证性

每次分析保存模型名、提示词契约版本、发送的请求 JSON、原始模型文本、结构化结果、使用量和状态，并关联到 `chart_history.id`。分析失败也会保留失败状态和不含密钥的错误文本。不会保存或生成“资料库流派权重”。
