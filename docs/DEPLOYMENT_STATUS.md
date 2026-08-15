# 当前部署状态

## 本地正式版本

- 古籍页面级文档：228
- 古籍片段：4,512
- 资料域：八字 120、扩展星命 65、历法术数 43
- 向量模型：`BAAI/bge-small-zh-v1.5`
- 错分类页面：已拒收《三命指迷赋》标题/《星命总括卷上》正文页面
- AI 分析：DeepSeek `deepseek-v4-flash`，SSE 流式接口已验证

## NAS 只读核验（2026-08-13）

NAS `http://192.168.1.60:8780` 当前仍运行旧发布版本：

- 古籍页面级文档：227
- 古籍片段：4,481
- 向量模型：`BAAI/bge-small-zh-v1.5`
- `/api/health`：正常
- `/api/references/status`：语义检索正常，但资料库落后本地版本
- `/api/ai/analyze/stream`：返回 `text/event-stream`，真实流式 AI 请求成功
- 固定沈阳测试盘：四柱和高级字段正常，但旧版本未命中沈阳地点档案，未应用真太阳时校正

## 未完成的生产动作

本轮未覆盖 NAS 正式目录，原因是 SSH 公钥尚未授权：

```text
ayuegege26@192.168.1.60: Permission denied (publickey,password)
```

网络、22 端口和主机密钥均正常；阻塞点仅为远端账号授权。因此不能宣称本地 228/4,512 已上线 NAS，也没有执行容器删除、重启或断电恢复演练。

## 候选发布包

当前已生成：

```powershell
.venv\Scripts\python.exe scripts\make_release_bundle.py --version 20260813-clean-semantic3
```

包路径：`artifacts/releases/guanxiang-bazi-20260813-clean-semantic3.tar.gz`

SHA-256：`DFB40FBA8B89B766345001F3F8A1D70ACEB8FC7502D676747F2B14561B42DAF5`

发布包包含源码、`web/dist`、`data/raw`、运维文档、净化后的 `release-data/observatory.db` 和古籍快照，并生成 `RELEASE-MANIFEST.json`。不包含：

- `runtime.env`
- `runtime-data/`
- `embedding.env`
- `runtime-model-cache/`
- API 密钥、Cookie、历史数据库和模型缓存

导入 NAS 前必须先备份 `runtime-data/observatory.db`，在 `8781` 候选端口启动验证，再切换正式容器；具体命令见 [OPERATIONS.md](OPERATIONS.md)。

导入时将包内 `release-data/observatory.db` 先复制为候选数据目录中的 `observatory.db`，不要直接覆盖正在使用的 `runtime-data/observatory.db`；候选端口健康检查和语义检索验证通过后，再按运维手册执行原子替换/重建容器。
