# Gleanix 8.0 — Investigation Loop Engine

Gleanix 不是又一个"deep research 流水线"。它是一个**调查循环引擎**:一个 Director 智能体拿着假设账本和北极星自主决定每一步——查什么、算什么、信什么、何时够了、**以什么形态交付**。系统不规定路径,只提供一套模型无法绕过的**信任内核**:证据账本、真实的引用核验、真实的 Python 计算、程序化交付闸门、对抗质询、可选的人工干预通道。

```
                    ┌──────────────────── DIRECTOR LOOP ────────────────────┐
                    │                                                        │
  ★北极星(每轮注入) │  central question · current_answer · confidence · gaps │
   防止探索跑偏      │                                                        │
                    │  假设账本: 立假设(observed/inferred+premises)           │
                    │           → 证据升降置信度 → 杀死死假设/证伪即进展        │
                    │                                                        │
                    │  investigate()   并行侦查(搜索/Chromium/MCP)            │
                    │  calculate()     真实 Python,数字必须真算                │
                    │  verify_evidence() 对抗性重访引用源(定向优先交付物引用)   │
                    │  stress_test()   不联网,纯推理自查基准率/终局性/一致性    │
                    │  update_answer() 早立working thesis,持续刷新北极星       │
                    │  record_hypothesis() / leave_blank()                   │
                    │  [可选] HUMAN STEERING — 运行中人工消息,读入即整合       │
                    │                                                        │
                    └── deliver(自选形态) ──╮                                │
                              ↑             │ 交付闸门:必检项未跑,拒收一次      │
                              │             ▼                                │
                              │        CHALLENGER 对抗质询 ────────────────────┘
                              │             │
                              ╰── 修正或用证据反驳(同一循环内) ──> 出品(+系统附录)
```

## 与众不同:这不是"提示词更长的 deep research"

多数"deep research"产品把智能体关进一条固定管道:规划 → 搜索 → 摘要 → 排版。模型只在每个格子里填空,交付形态、认知深度、何时该停,全由工程师提前定死。Gleanix 反过来:**给模型一个循环和一套无法绕过的护栏,把"怎么查、查多深、何时够、交付成什么样子"全部还给模型的判断力**。下面每一条都对应代码里真实存在的机制,不是宣传语。

| | 常见 deep research | Gleanix 8.0 |
|---|---|---|
| 控制流 | 固定流水线:规划→搜索→写报告 | **Loop engineering**:模型自主决定每一步,预算与质询是唯一的墙 |
| 主线锚点 | 无——容易被支线带偏 | **北极星**(`update_answer`):working thesis 早立、持续刷新,每轮状态板顶部展示,探索可以远,主线不丢 |
| 认知方式 | 搜集→总结,事实与推论不分 | **观察 vs 推理是一等公民**:每条信念标 `observed`(来源直说)或 `inferred`(自己推的)+ `premises`(推理依据),质询器专门审"推理本身站不站得住脚",不是只查 URL 对不对 |
| 交付物 | 格式化长报告 | **模型自选形态**:判决备忘录、致命矛盾清单、数学拆解、时间线、带置信度的概率预测……并说明为何选这个形态 |
| 进行中事件 | 把中场快照当终局(经典 bug) | **LIVE/DEVELOPING 规则**:强制给每条状态性事实打时间戳,交付前用新鲜度过滤器(pd/pw)重新核实最新状态,"领先 1-0"绝不写成"赢了 1-0" |
| 交付前把关 | 靠 prompt 自觉("请记得验证") | **程序化交付闸门**:第一次 `deliver` 若 `verify_evidence`/`stress_test` 从未跑过,引擎直接拒收并说明缺什么——不是提示,是强制 |
| 引用核验 | 数 URL 个数,或压根不重访 | **重新抓取逐条核验**:supported/not_found/contradicted/unreachable/**time_sensitive**;且**优先核验交付物实际引用的 URL**(审计发货的东西,而非仓库里囤的东西) |
| 来源分级 | 一切文本等价 | **UGC 三级来源**:Reddit/论坛/wiki/评论永远只是线索,不能单独承重——已知一条 13 词的植入评论就能带偏研究型智能体,承重事实必须 tier-1 佐证 |
| 数字 | LLM 心算 | **`calculate` 强制真算**,代码存档 `workspace/calculations/` 作审计痕迹;承重数字要求 2+ 独立源交叉验证 |
| 一致性检查 | 无,或仅靠人读 | **`stress_test`**:不联网,纯世界模型推理,专查基准率荒谬、物理/逻辑限制、内部矛盾、终局性误判、隐藏假设 |
| 任务适应性 | 访谈定死一份 brief,跑起来就不能改 | **可选的运行中人工干预**:调查直播板上一个输入框,消息排队等下一轮读入,优先级高于网页内容,但审计纪律不因干预而放松 |
| 分析轴 | 单轴综述 | **定量 × 人性双轴**:数学与行为冲突之处就是故事本身 |
| 不知道时 | 硬写圆场 | **`leave_blank` 留白给人工**,是一等公民交付物,而非失败 |
| 质检 | 打分表,走过场 | **Challenger 九路对抗攻击**(见下),Director 必须修正或用账本证据反驳 |
| 断点 | 崩溃即重来 | **账本即真相**:SQLite 断点续跑,交付草稿从不丢失,预算耗尽时从账本组装应急交付物 |

## 信任内核(模型不可绕过)

- **证据账本(SQLite,WAL 模式)**:每条断言带 `(claim, source_url, quote)` 与核验标签;交付物结尾自动附加**系统附录**(核验统计、假设与推理账本终态、留白清单),由引擎生成,模型无法篡改。
- **程序化交付闸门**:第一次调用 `deliver` 时,引擎读账本(而非模型自称)检查 `verify_evidence`/`stress_test` 是否真的跑过——没跑,拒收一次,说明缺什么。resume-safe:断点续跑不会重复拦截,强制交付(预算耗尽)时自动放行。
- **程序化质询**:Challenger 先做确定性检查(凭空 URL、被证伪断言未标注),再做九路 LLM 审计——修辞骗不过。
- **定向核验(claim-level auditability)**:挑战轮前,引擎正则提取交付物**实际引用**的 URL,把它们排到核验队列最前面——已核实过的行不重复抓取,新调用只扩大覆盖面。审计"发货的东西",不是账本里囤积最多的那些。
- **预算护栏**:循环最多花 85% 预算,预留质询与交付;耗尽时强制交付,连模型都失联时由引擎从账本组装**应急交付物**。交付物无论如何都会落盘,已交付草稿绝不因后续崩溃而丢失。
- **最小权限**:研究子代理只读(搜索/抓页/Chromium/MCP);`calculate` 只属于 Director,不暴露给摄入原始网页的子代理。

## Challenger 九路攻击面

1. **凭空断言**——present/past 陈述查无来源
2. **标签违规**——账本已标 not_found/contradicted/unreachable 却被当事实写
3. **数字未算**——承重结论没有对应的 `calculate` 执行记录
4. **谄媚结论**——迎合目标隐含前提,超出证据支撑范围(捧杀/唱衰都算)
5. **藏起诚实**——账本里能看到的矛盾/缺口被交付物抹平
6. **陈旧/非终局快照**——把 time_sensitive 证据或进行中事件当作终局呈现
7. **不自洽**——基准率、算术、时间线、物理限制说不通,或与自身其他断言矛盾
8. **推理断裂**——审查 premises 是否真的支撑结论,前提本身是否也只是未证实的推论
9. **来源脆弱**——承重事实压在单一来源、unreachable 来源或 UGC 上,没有 tier-1 佐证或显式单源标注

## 工具面

| 工具 | 说明 |
|---|---|
| `investigate` | 并行研究子代理(Brave 搜索、HTTP/PDF 抓取、**headless Chromium 一手渲染**、**视觉解析** `analyze_image`、美股优先 SEC EDGAR、`mcp_servers.json` 中所有 MCP 工具);单任务超时保护,不拖死主线 |
| `calculate` | 子进程真实 Python,60s 超时,代码存档 `workspaces/<run>/calculations/` |
| `verify_evidence` | 按需对抗核验,返回统计 + 全部问题断言(含 time_sensitive) |
| `stress_test` | 不联网,纯推理世界模型自查:基准率 / 物理逻辑限制 / 内部一致性 / 终局性 / 隐藏假设 |
| `update_answer` | 更新北极星:central question 的 running best answer + 置信度 + 仍待解决的缺口 |
| `record_hypothesis` | 假设账本增改(轴向 quant/human/structural,`kind` observed/inferred + `premises`,置信度 0-1) |
| `leave_blank` | 留白给人工:问题 + 受阻原因 + 人工可为 |
| `deliver` | 结束循环,自选交付形态;首次调用受交付闸门检验 |

## 体验四件套

**① 首跑自检(doctor)** — 真实连通性测试,每个失败项给确切修复命令:
```bash
python doctor.py
```

**② 调查直播板** — 每次运行自动在 `http://127.0.0.1:8765` 起本地看板(纯 stdlib,零依赖零上云):实时看**★北极星**(central question + 当前最佳答案 + 置信度 + 缺口)、**假设置信度曲线随证据起落**(标注 obs/inf)、核验标签变色(含 time_sensitive)、Director 行动流、预算燃烧条。跑完之后也能用:
```bash
python board.py        # 浏览所有历史调查
```

**③ 运行中人工干预(可选)** — 直播板上一个输入框,任何时候都能给正在跑的调查发一条消息(纠偏、追加线索、新约束、要求尽快交付)。消息排队,Director 下一轮开头读入并整合,优先级高于网页内容,但审计纪律(来源、计算、核验)不因干预而放松。默认开启,`config.STEERING_ENABLED` 可关闭。

**④ 查账档案(Audit Dossier)** — 每次调查自动生成单文件 `dossier.html`,离线可用、转发即审计:交付物 + 全部证据(断言→原文引言→核验判定→来源链接)+ **北极星**+ **假设与推理账本终态**(含 premises)+ **实际执行的计算代码** + 运行中人工干预记录 + 留白清单。口号:**不要信我们,来查账。**

## 安装与配置

```bash
pip install -r requirements.txt
playwright install chromium      # 一手 JS 渲染
cp .env.example .env             # 填 LLM_API_KEY / BRAVE_SEARCH_API_KEY
cp mcp_servers.example.json mcp_servers.json   # 可选:接入任意 MCP server
python doctor.py                 # 自检通过再开跑
```

> MCP 安全提示:研究代理摄入不可信网页内容,只接入在 prompt injection 下无害的 MCP server(只读 API 可以;会写入/执行的不行)。

## 使用

```bash
python main.py                                    # 调查前探讨:先聊清楚,再放引擎出去跑
python main.py --objective "调查 [Project X] 的真实硬件 ROI 与代币通胀螺旋,验证开发进度真伪"
python main.py -i --objective "大概想查一下X"      # 带初始想法进入访谈细化
python main.py --resume run_1783416052_a1b2c3     # 断点续跑(崩溃/Ctrl+C 后从检查点继续)
python main.py --resume run_xxx --budget 800000   # 续跑并追加预算(总预算=新值,已花的计入)
python main.py --objective "..." --budget 500000  # 覆盖 token 预算
```

**调查前探讨(访谈)**:不带 `--objective` 启动即进入。访谈围绕六个维度:这次调查服务于什么判断/决策、实体消歧、范围与时间、定量×人性两轴的侧重、**你的先验怀疑**、红线约束。产出的调查简报中,你的怀疑会作为**种子假设**写入假设账本——标注为"待检验,而非待证实",引擎证伪它与证实它同等有价值(反谄媚设计)。访谈用独立的小预算,不占调查预算;不问报告格式——交付形态是引擎自己的事。

**跑起来之后并非一成不变**:目标一旦确定,主干由 Director 自主运行,并不需要人工介入——但如果情况变了(新约束、想追加方向、发现问题想立刻叫停),直播板的输入框随时可用,不必重启或重新访谈。

交付物在 `workspaces/<run_id>/deliverable.md`,计算审计痕迹在同目录 `calculations/`。

## 代码结构

| 文件 | 职责 |
|---|---|
| `agent/director.py` | **核心循环**:北极星状态板、元工具、交付闸门、定向核验、强制交付、应急交付 |
| `agent/challenger.py` | 对抗质询:程序化检查 + 九路 LLM 审计,对照三本账 |
| `agent/researcher.py` | 研究子代理(ReAct,同轮工具并行,来源分级+三角验证,结构化证据 + leads) |
| `agent/verifier.py` | 引用核验:并行重访来源,逐断言判定(含 time_sensitive),支持交付物引用优先级 |
| `agent/calculator.py` | 定量计算沙盒(子进程 + 超时 + 存档) |
| `agent/tools.py` / `browser.py` / `mcp_tools.py` | 只读工具注册表 / 共享 Chromium / 通用 MCP 加载 |
| `agent/vision.py` | 视觉解析:图表/示意图/截图 → 结构化数据(仅 URL,走统一客户端计预算) |
| `agent/llm.py` / `store.py` | 统一 LLM 客户端(预算)/ SQLite 账本(WAL、断点续跑、北极星与人工干预表) |
| `agent/interviewer.py` | 调查前探讨:多轮访谈 → 调查简报 + 种子假设(独立小预算) |
| `agent/board.py` | 调查直播板:stdlib HTTP + 单页看板,北极星/置信度轨迹/人工干预输入实时可视化 |
| `agent/dossier.py` | 查账档案:单文件离线 HTML,证据/假设/计算/干预记录全量可复核 |
| `doctor.py` | 首跑自检:LLM/搜索/Chromium/存储真实连通性测试 |
| `agent/orchestrator.py` | 薄引导层:生命周期、预算、落盘保证、续传、种子假设入账本 |

### 历代遗留

7.x 的固定流水线模块(`planner.py`、`synthesizer.py`、`reflector.py`)与 6.0 遗留(`executor.py`、`skills.py`、`debater.py`、`state_manager.py`、`gleanix_mcp_server.py`、`test.py`、`scratch/`)均已不再被引用,确认 git 提交后可删除。(`interviewer.py` 已在 8.0 重写复活为调查前探讨。)

---
*路径交给模型,信任交给工程。*
