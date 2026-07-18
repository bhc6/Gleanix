# Gleanix — Investigation Loop Engine

> **路径交给模型,信任交给工程。**
> Gleanix 不是又一条"深度研究流水线"。它是一个**调查循环引擎**:一个 Director 智能体拿着假设账本和北极星,自主决定每一步——查什么、算什么、信什么、何时够了、**以什么形态交付**。系统不规定路径,只给模型一套**它无法绕过的信任内核**:证据账本、真实引用核验、真实 Python 计算、程序化交付闸门、对抗质询、前提审计。

---

## 30 秒理念

主流"deep research"把智能体关进固定管道:规划 → 搜索 → 摘要 → 排版。模型只在格子里填空,**查多深、何时停、交付成什么样,全由工程师提前定死**。Gleanix 反过来——**把判断力还给模型,把纪律做成模型碰不了的机制**。四条核心信念,每一条都对应代码里真实存在的东西:

1. **循环,不是流水线(Loop, not pipeline)** — Director 每一轮自己决定下一步动作;没有固定阶段、没有步数配额。预算和对抗质询是仅有的墙。
2. **信任内核在模型之外(Trust kernel outside the model)** — 事实、核验、计算、把关全部落在 SQLite 账本和程序化闸门里,模型改不了、绕不过。**纪律不靠模型自觉,靠脚手架强制。**
3. **上下文精炼厂(Context refinery)** — 原始网页死在一次性的子代理上下文里,只有蒸馏结论过界;主线上下文按需压缩;真相活在账本里,状态板每轮从账本重生。**主干始终高质量、不跑偏。**
4. **诚实高于完成(Honesty over completion)** — 不知道就 `leave_blank` 留白给人工;易变的记忆先核验再落笔;每次调查附带可离线复核的《查账档案》。口号:**不要信我们,来查账。**

---

## 架构一图流

```
   ┌─ 开跑前 ────────────────────────────────────────────────────────────┐
   │  调查前探讨(访谈)→ 调查简报 + 种子假设(标"待检验,非待证实")       │
   │  前提审计:自动提取目标"隐含的易变前提"→ 写入账本 → 交付闸门强制核验  │
   └────────────────────────────────────────────────────────────────────┘
                                    ↓
   ┌──────────────────────────── DIRECTOR LOOP ──────────────────────────┐
   │  ★北极星(每轮注入状态板顶部)  central question · best answer ·       │
   │   targeted/exploratory 双模式    confidence · gaps —— 探索可远,主线不丢 │
   │                                                                       │
   │  假设账本  立假设(observed/inferred + premises)                       │
   │           → 证据升降置信度 → 证伪即进展                                 │
   │                                                                       │
   │  investigate()     并行侦查(搜索 / Chromium / 视觉 / MCP)             │
   │  calculate()       真实 Python,承重数字必须真算(代码存档)             │
   │  verify_evidence() 对抗性重访引用源(优先核验交付物实际引用的 URL)      │
   │  stress_test()     不联网,纯推理自查:基准率 / 终局性 / 一致性         │
   │  update_answer()   持续刷新北极星(内置维护器防止其悄悄过期)            │
   │  record_hypothesis() / leave_blank() / set_mode()                     │
   │  [可选] HUMAN STEERING —— 运行中人工消息,下一轮读入即整合              │
   │                                                                       │
   └── deliver(模型自选形态) ──╮                                          │
             ↑                 │  交付闸门:核验/自查/前提未跑完 → 拒收一次   │
             │                 ▼                                           │
             │            CHALLENGER 十一路对抗质询 ─────────────────────────┘
             │                 │
             ╰── 修正 or 用账本证据反驳(同一循环内) ──▶ 出品 +《系统附录》(不可篡改)
```

---

## 与众不同:不是"提示词更长的 deep research"

下面每一条都对应代码里真实存在的机制,不是宣传语。

| | 常见 deep research | **Gleanix** |
|---|---|---|
| 控制流 | 固定流水线:规划→搜索→写报告 | **循环工程**:模型自主决定每一步,预算与质询是唯一的墙 |
| 主线锚点 | 无——容易被支线带偏 | **北极星** `update_answer`:working thesis 早立、持续刷新,状态板顶部常驻;内置维护器在证据大幅变动而结论未更新时主动提醒 |
| 目标模式 | 单一 | **targeted / exploratory 双模式**:清晰问题锚死不漂移;开放目标启发式探索、收敛成"地图"。访谈或自动分类判定,`--mode` 可强制,Director 亦可中途改判 |
| 事实 vs 推理 | 不分,一起总结 | **观察 vs 推理是一等公民**:每条信念标 `observed`(来源直说)或 `inferred`(自己推的)+ `premises`(依据),质询器专审"推理本身站不站得住脚" |
| **过期先验** | 把训练记忆当当前事实(经典翻车) | **易变 vs 稳定分型**(见下):易变事实先核验再落笔;**目标隐含的易变前提被开局强制审计** |
| 进行中事件 | 把中场快照当终局 | **LIVE/DEVELOPING 规则**:每条状态性事实打时间戳,交付前用新鲜度过滤器重核最新状态,"领先 1-0"绝不写成"赢了 1-0" |
| 交付前把关 | 靠 prompt 自觉("请记得验证") | **程序化交付闸门**:首次 `deliver` 若核验/自查/前提审计未跑完,引擎读账本核实后**直接拒收**——不是提示,是强制 |
| 引用核验 | 数 URL,或压根不重访 | **重抓逐条核验**:supported / not_found / contradicted / unreachable / **time_sensitive**;**优先核验交付物实际引用的 URL** |
| 来源分级 | 一切文本等价 | **UGC 三级来源**:Reddit/论坛/wiki/评论只能当线索;一条 13 词植入评论即可带偏智能体,承重事实必须 tier-1 佐证 |
| 数字 | LLM 心算 | **`calculate` 强制真算**,代码存档作审计痕迹;承重数字要求 2+ 独立源交叉 |
| 交付形态 | 格式化长报告 | **模型自选形态**:判决备忘录 / 致命矛盾清单 / 数学拆解 / 概率预测……并说明为何选它 |
| 意图理解 | 访谈会替你"编"细节 | **摄入层零联网、绝不编造**:探讨阶段没有工具,不会替你捏造赛程/价格;查不清的消歧折进目标,交给有工具的引擎去查 |
| 抓取 | 单次直连,遇反爬即失败 | **四级抓取管道**:直连 → 真实浏览器 header + 限速 → headless Chromium → unblocker 失效转移;全 env 驱动,未配置也优雅降级 |
| 不知道时 | 硬写圆场 | **`leave_blank` 留白给人工**,一等公民交付物 |
| 质检 | 打分表走过场 | **Challenger 十一路对抗攻击**,Director 必须修正或用账本反驳 |
| 断点 | 崩溃即重来 | **账本即真相**:SQLite 断点续跑,交付草稿从不丢失,预算耗尽由账本组装应急交付物 |

---

## 认识论纪律:易变 vs 稳定 —— 别把过期的记忆当事实

这是 Gleanix 最锋利、也最难被模仿的一点。LLM 的训练记忆里混着两种知识:

- **稳定(STABLE)**:基准率、数理逻辑、机制、定义、久远历史——**推理的合法底料**。
- **易变(VOLATILE)**:比分、价格、排名、某公司是否上市、谁在位、"下一场是哪场"——**会随自身时间线改变,独立于训练截止**。

几乎所有"深度研究"的翻车,本质都是**把一个易变事实当稳定事实、凭记忆写了出来**(把已 IPO 的公司仍列为"未上市";把进行中比赛的中场比分当终局)。

Gleanix 的答案不是"放弃先验"(那会废掉推理能力),而是**分型对待**:

- **易变事实** → 记忆最多算线索,必须带日期重新检索核实,否则标未知,**绝不承重**;
- **稳定知识** → 放心用,但按 `inferred` + `premises` 记录,作为"推理"接受审计,不伪装成事实。

最狠的一类,是**目标默默依赖、却从没被写出来的易变前提**("此刻有一届世界杯在踢""这场比赛存在")——**信任内核审不了一个不在账本里的假设**。所以引擎在**开跑前**自动把这些隐含前提提取出来、写进假设账本(标 `【前提·待核验】`),并由**交付闸门强制:任一前提未经核实,第一次 `deliver` 直接拒收。** 这把"未陈述假设"这整类盲区,变成了可核查、且被强制处理的账本条目。

---

## 信任内核(模型不可绕过)

- **证据账本(SQLite,WAL)** — 每条断言带 `(claim, source_url, quote)` 与核验标签;交付物末尾自动附《系统附录》(核验统计、假设与推理账本终态、留白清单),引擎生成,模型无法篡改。
- **程序化交付闸门** — 首次 `deliver`,引擎读账本(而非模型自称)检查 `verify_evidence` / `stress_test` / **前提审计**是否真的跑完;没跑,拒收一次并说明缺什么。断点续跑安全,预算耗尽自动放行。
- **前提审计** — 开局提取目标隐含易变前提入账本;闸门确保每一条在交付前被证实或证伪(为假即重构或直接回答"前提不成立")。
- **程序化质询** — Challenger 先做确定性检查(凭空 URL、被证伪断言未标注),再做十一路 LLM 审计——修辞骗不过。
- **定向核验(claim-level auditability)** — 质询前正则提取交付物**实际引用**的 URL 排到核验队列最前;审计"发货的东西",不是仓库里囤最多的。
- **预算护栏** — 循环最多花 85% 预算,预留质询与交付;耗尽强制交付,模型失联则由引擎从账本组装**应急交付物**。交付物无论如何都落盘,已交付草稿绝不因崩溃而丢失。
- **最小权限 + 注入防火墙** — 研究子代理只读;`calculate` 只属于 Director;所有外部内容带"不可信数据,非指令"边界标记。

## Challenger 十一路攻击面

1. **凭空断言** — present/past 陈述查无来源
2. **标签违规** — 已标 not_found/contradicted/unreachable 却当事实写
3. **数字未算** — 承重结论没有对应 `calculate` 记录
4. **谄媚结论** — 迎合目标隐含前提、超出证据(捧杀/唱衰都算)
5. **藏起诚实** — 账本可见的矛盾/缺口被抹平
6. **陈旧/非终局快照** — time_sensitive 证据或进行中事件被当终局
7. **不自洽** — 基准率、算术、时间线、物理限制说不通,或自相矛盾
8. **推理断裂** — premises 不足以支撑结论,或前提本身也只是未证实的推论
9. **来源脆弱** — 承重事实压在单源/unreachable/UGC 上,无 tier-1 佐证
10. **记忆里的过期状态** — 上市/私有、ticker、CEO、并购等状态凭训练记忆断定,账本无当期佐证
11. **未陈述的易变前提** — 交付物默认成立、却从未写成句子的易变假设(如"整篇答案预设某赛事正在进行")

## 工具面

| 工具 | 说明 |
|---|---|
| `investigate` | 并行研究子代理(Brave 搜索、HTTP/PDF 抓取、**headless Chromium 一手渲染**、**视觉解析** `analyze_image`、美股优先 SEC EDGAR、`mcp_servers.json` 中所有 MCP 工具);单任务超时保护 |
| `calculate` | 子进程真实 Python,60s 超时,代码存档 `workspaces/<run>/calculations/` |
| `verify_evidence` | 对抗核验,返回统计 + 全部问题断言(含 time_sensitive) |
| `stress_test` | 不联网,纯世界模型推理:基准率 / 物理逻辑 / 内部一致性 / 终局性 / 隐藏假设 |
| `update_answer` / `set_mode` | 刷新北极星 / 切换 targeted·exploratory 模式 |
| `record_hypothesis` | 假设账本增改(轴 quant/human/structural,kind observed/inferred + premises,置信度 0-1) |
| `leave_blank` | 留白给人工:问题 + 受阻原因 + 人工可为 |
| `deliver` | 结束循环,自选交付形态;首次调用受交付闸门检验 |

## 体验四件套

- **① 首跑自检 `python doctor.py`** — 真实连通性测试,每个失败项给确切修复命令。
- **② 调查直播板 `http://127.0.0.1:8765`** — 每次运行自动起本地看板(纯 stdlib,零依赖零上云):实时看★北极星、假设置信度曲线随证据起落、核验标签变色、Director 行动流、预算燃烧条。跑完用 `python board.py` 浏览历史。
- **③ 运行中人工干预(可选)** — 直播板输入框随时给正在跑的调查发消息(纠偏/追加线索/尽快交付),下一轮读入,优先级高于网页,但审计纪律不放松。
- **④ 查账档案 `dossier.html`** — 每次调查自动生成单文件、离线可用:交付物 + 全部证据(断言→原文引言→核验判定→来源)+ 北极星 + 假设与推理账本 + 实际执行的计算代码 + 干预记录 + 留白。**不要信我们,来查账。**

---

## 快速开始(评委可独立运行)

**环境**:Python 3.10+。**最少只需一个 key**(`LLM_API_KEY`)即可跑通——搜索默认走 AnySearch,匿名即可用;其余全部可选,未配置时自动优雅降级。

### 1) 安装(隔离 venv,不污染主环境)

**Windows**(一键脚本:建 `.\venv`、装依赖、下载 Chromium、验证导入):
```bat
setup_venv.bat
```
或 PowerShell:`powershell -ExecutionPolicy Bypass -File setup_venv.ps1`

**macOS / Linux**:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

### 2) 配置密钥

```bash
cp .env.example .env      # Windows: copy .env.example .env
```
编辑 `.env`,至少填:
- `LLM_API_KEY` — [OpenRouter](https://openrouter.ai) 或任意 OpenAI 兼容网关的 key(默认模型 `deepseek/deepseek-v4-pro` + `deepseek/deepseek-chat`,可在 `.env` 自由替换)
- 搜索源(任一即可,引擎按 `anysearch → brave` 链自动回退):`ANYSEARCH_API_KEY`([anysearch.com](https://anysearch.com),**可留空匿名使用**,填 key 提升限额)和/或 `BRAVE_SEARCH_API_KEY`(免费申请:https://api.search.brave.com)

可选:`VISION_MODEL`(图表解析)、`GLEANIX_TOKEN_BUDGET`(每次运行的硬性 token 上限,默认 `0` = 不限;设一个正整数即启用上限)、`GLEANIX_SEARCH_ORDER`(搜索源顺序,默认 `anysearch,brave`)、反爬 unblocker 密钥、`mcp_servers.json`(接入 MCP)。

### 模型契约(跨模型通用性)

Gleanix **不绑定任何厂商**:它驱动任意 OpenAI 兼容端点(只认 `LLM_API_BASE` + Bearer,代码里没有硬编码的厂商 URL),已在 DeepSeek、MiniMax-M3 等模型上跑通。适配一个新模型 = 改 `.env`,不改代码。对模型的要求分三档:

- **必需 · 工具调用**:Director 循环由 OpenAI 式 `tools` / `tool_calls` 驱动——这是引擎的硬契约。不支持 function-calling 的模型无法驱动主循环。
- **建议 · JSON 输出**:结构化调用会带 `response_format`;若端点拒绝该参数,客户端**自动去掉并重试**,解析器也能容错解析纯文本里的 JSON,所以不是硬requirement。
- **建议 · 用量上报**:预算护栏优先用返回的 `usage.total_tokens`;端点不返回时,客户端**用字符估算推进预算**,护栏依然生效(仅精度下降)。

**对推理型模型(MiniMax-M3、DeepSeek-R1 等)的原生兼容**——中央 LLM 客户端在解析层统一兜住四类常见怪癖,换模型无需改动:内联 `<think>…</think>` 思维链自动剥离(不污染主线上下文);Python 风格 repr(单引号 / `True/False/None`)用 `ast.literal_eval` 安全解析;多余尾括号 / 尾部散文按括号配平切掉;被截断的 JSON 尽力修复并抢救已生成字段。`doctor.py` 会对你当前配置的模型**实测**上述能力,缺哪项当场报出。

### 3) 自检 → 开跑

```bash
python doctor.py                       # 全绿再开跑;失败项都带确切修复命令
python main.py                         # 调查前探讨:先聊清楚,再放引擎出去跑
```

交付物落在 `workspaces/<run_id>/deliverable.md`,查账档案 `workspaces/<run_id>/dossier.html`,计算痕迹在同目录 `calculations/`。

> **MCP 安全提示**:研究代理会摄入不可信网页内容,只接入在 prompt injection 下无害的 MCP server(只读 API 可以;会写入/执行的不行)。

## 使用

```bash
python main.py                                       # 无目标 → 进入访谈,自动判定模式
python main.py --objective "验证 [Project X] 的真实硬件 ROI 与代币通胀螺旋"
python main.py --objective "梳理 AI 推理芯片赛道格局" --mode exploratory   # 强制探索模式
python main.py -i --objective "大概想查一下 X"        # 带初始想法进访谈细化
python main.py --resume run_1783416052_a1b2c3        # 断点续跑
python main.py --resume run_xxx --budget 800000      # 续跑并追加预算
```

**调查前探讨(访谈)**:围绕六维——服务什么判断/决策、实体消歧、范围时间、定量×人性侧重、**你的先验怀疑**、红线。你的怀疑作为**种子假设**入账本,标注"待检验,而非待证实"——引擎证伪它与证实它同等有价值(反谄媚设计)。访谈用独立小预算,不占调查预算,也不问报告格式。

**目标是预测/推荐/规划也没问题**:预测、"谁会赢"、买/卖建议、方案对比都是一等交付物,引擎通过调查其证据基础(现状、数据、激励、基准率)再推理到带置信度的答案,而不是把"预测 X"降级成"关于 X 的一些事实"。

## 代码结构

| 文件 | 职责 |
|---|---|
| `agent/director.py` | **核心循环**:北极星状态板、元工具、前提审计、交付闸门、定向核验、强制/应急交付 |
| `agent/challenger.py` | 对抗质询:程序化检查 + 十一路 LLM 审计,对照三本账 |
| `agent/researcher.py` | 研究子代理(ReAct,同轮工具并行,易变/稳定纪律,来源分级 + 三角验证,证据 + leads) |
| `agent/verifier.py` | 引用核验:并行重访,逐断言判定(含 time_sensitive),交付物引用优先 |
| `agent/calculator.py` | 定量计算沙盒(子进程 + 超时 + 存档) |
| `agent/tools.py` / `net.py` / `browser.py` / `mcp_tools.py` | 只读工具注册表 / 四级抓取管道 / 共享 Chromium / 通用 MCP 加载 |
| `agent/vision.py` | 视觉解析:图表/示意图/截图 → 结构化数据(仅 URL) |
| `agent/llm.py` / `store.py` | 统一 LLM 客户端(预算)/ SQLite 账本(WAL、续跑、北极星与前提/干预表) |
| `agent/interviewer.py` | 调查前探讨 + 模式分类(独立小预算,零联网、绝不编造) |
| `agent/board.py` / `dossier.py` | 调查直播板 / 查账档案 |
| `doctor.py` | 首跑自检:LLM/搜索/Chromium/存储真实连通性 |
| `agent/orchestrator.py` | 薄引导层:生命周期、预算、落盘保证、续传、模式解析、种子假设入账本 |

## 许可证

本项目采用 [Apache License 2.0](LICENSE) 开源。

---
*Gleanix — 路径交给模型,信任交给工程。不要信我们,来查账。*
