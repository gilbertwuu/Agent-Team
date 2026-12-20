# Agent Team 配置指南

[中文首页](../README.md) · [English](setup.en.md) · [测试与性能](tests.md)

<a id="team"></a>

## 飞书群内多轮自主协作

1. 新建和复制的岗位先读[公司基础工作规范](../plugins/agent-team/skills/new-agent/references/employee-basics.md)和本岗规范，再判断是否调用 `collaborate`。逐岗考核、授权。老员工按[迁移与回退指南](../plugins/agent-team/skills/collaborate/migration.md)先盘点、隔离演练，再趁空闲切换。
2. 在支持文件锁的 macOS 或 Linux 上，按[运行说明](../plugins/agent-team/skills/collaborate/runtime.md)配置可信宿主、Python 3.10+、含 FastMCP 的 MCP Python SDK 和已登录的 Codex CLI。公开版命令为 `$agent-team:collaborate`，两种发行包的员工卡共用内部标识 `new-agent:collaborate`。
3. 给可信宿主接入[飞书群发布器](../plugins/agent-team/skills/feishu/public.md)，逐岗核对身份、入群、资料授权和送达回执。在授权群里 @ 一位负责人，检查每次交接是否实时可见、原问题是否仅由负责人答复一次。安装插件不会自动连接机器人、改变定时任务或启用私聊。

下方名册示例也适用于原有信箱流程。同一群任务只走一个入口。

<a id="pool"></a>

## 从正式员工中按需分工

可以说 `new agent。这个话题值得拍吗？用现有员工，先只看分工方案。` 只有裸命令且无待办时先问任务，有待办时按交接卡接续。协作不跳过原有考核。

| 情况 | 处理 |
|---|---|
| 现有证据足够 | 发起人独立完成，不发单。 |
| 判断取决于历史表现 | 找能读完整报告的同事，询问相近案例、指标、期间和局限。只回传相关依据。发起人说明保留或改变初判的理由，给出一份建议。 |
| 要求独立把关 | 另选未参与取证的复核人，证据齐后复核最终原稿。 |
| 忙碌、缺权限或缺能力 | 先找已授权的替代人选。忙碌则等待或请用户定优先级，缺能力先提补训和复验。招聘另需本人批准。 |

**接入现有工作区**　按[员工池说明](../plugins/agent-team/skills/collaborate/pool.md)核对公司名册。由可信宿主登记资格、有效期、来源和地址，先做只读计划，再按授权占用、握手、接单、回传和关单。可用仓库 tools/test_pool.py 复现。员工池仅管理单期分工，结束后保留岗位、既有权限、定时、交接与成果。安装不会自动开通云端服务、订阅事件或外发。

从本地样稿开始。团队也可以只在本地交付文件，全程无需机器人。需要定时或问答时，再逐项开通。

## 安装和运行条件

- **对话搭建**。按[首页](../README.md)安装，打开新会话输入 `$agent-team:new-agent`。若找不到入口，先用 `codex plugin --help` 检查本机支持的命令，核对[市场清单](../.agents/plugins/marketplace.json)中的来源 `gilbertwuu` 和[插件名](../plugins/agent-team/plugin.json) `agent-team`。也可让助手直接读取解压版技能文件。
- **命令演练**。下面的命令适用 macOS 或 Linux 的常见 shell。先克隆仓库并进入根目录，后续代码块在**同一终端**依次运行。只有解压包时，从解压后的插件根目录起步，将第一行改成 `S="$PWD/skills"`。仓库中的 `tools/` 和 `docs/` 不在插件 ZIP 里。
- **依赖**。目录工具需要 Python 3.9+。纯文字卡只用标准库，处理图片需 Pillow，可在独立环境安装 `python3 -m pip install Pillow`。企业微信和飞书的 Node 示例建议用已测的 Node.js 22.23.2，部分测试依赖 `node:sqlite`。仅做目录演练无需 Node。
- **配置存放**。插件清单控制安装。岗位规范写在私有工作区，卡片输入为每期 JSON。定时、登录和凭据由实际执行环境管理。无需全局配置文件，不在插件源码里填账号。

<a id="workspace"></a>

## 1 · 建一个临时工作区

这里只演示目录结构。`mktemp` 先建立独立空目录，`add` 要求根目录已存在。正式使用时由助手在你确认的公司目录里建岗。

```sh
S="$PWD/plugins/agent-team/skills"
DEMO="$(mktemp -d)"
L="$S/new-agent/scripts/layout.py"
python3 -B "$L" --root "$DEMO" add --department Product --role Research
python3 -B "$L" --root "$DEMO" add --department Product --role Analysis --role Design
python3 -B "$L" --root "$DEMO" check
```

```text
00 组织结构.md
departments/
└── Product/
    ├── 部门名册.json
    ├── 部门工作规范.md
    ├── 公共能力/
    ├── 汇总与质检/
    ├── Research/
    │   ├── 工作规范.md
    │   ├── 交接卡.md
    │   ├── 考核/
    │   └── 运行记录/
    ├── Analysis/
    └── Design/
```

第一次 `add` 给首岗预留长期位置。第二次加入两个平级岗位，生成公共能力和汇总目录。`Analysis`、`Design` 各有与 `Research` 相同的四项基础资料。

| 命令 | 作用与边界 |
| --- | --- |
| `add` | 更新名册和导航，已登记岗位保留原工作。新建的规范和交接卡仍须填写。 |
| `check` | 只读检查结构、名册和链接。看到 `PASS` 后仍需独立验收业务。 |
| `sync` | 仅在确认自动导航缺失或过期时按名册重建。遇到冲突先检查旧路径和正在使用的入口。 |
| `org` | 第 5 步通过组织验收且获准后，按部门提供 `--evidence`。脚本检查文件存在且非空，内容需另核。见[目录规则](../plugins/agent-team/skills/new-agent/references/layout.md)。 |

<a id="team"></a>

## 2 · 配置协作与交接

从共同目标往回拆。下面是一份可交给助手的任务说明。它应保存在你的项目中，作为工作规范和交接卡的内容。岗位名、材料名和里程碑可替换。

> 周五评审只决定新手引导先改哪一步。成果为一份本地改版方案，附一个原型草稿和验证计划。只读本期匿名访谈和转化表。先确认角色与运行方式，不自动开通服务。

| 岗位 | 启动条件和输出 | 不能通过时 |
| --- | --- | --- |
| Research | 访谈已脱敏。交问题清单，每条带出处和反例。 | 缺原文就标记待核，不能编造引用。 |
| Analysis | 同期转化表已就绪。交逐步流失率、分母和用户范围。 | 时段或人群不一致就分组，说明不可比。 |
| Design | 两份结果均已交接。将方案中的每一项改动关联到证据，写出验证办法。 | 依据冲突时交回具体问题，不替用户选定方案。 |
| 汇总与质检 | 核对三份材料的版本与缺口。验收后只保留一份正式方案，附出处与待决项。 | 标明问题、负责人和复验条件，修正后再验受影响部分。 |

**让岗位真正接上。** 给同一轮工作一个共同编号，例如 `onboarding-01`。各自写到自己岗位的运行记录里。每次交接记下期次、负责人、输入版本、输出路径、未解决问题和下一位接手人。汇总入口只读本期成果。缺一岗时按约定等候或标明缺口，不拿上期稿顶替。

**并行和顺序。** Research 与 Analysis 可以在支持独立任务的执行环境并行。共用账号有冲突就排队。Design 等齐两份材料。只有一个会话时，需经确认顺序处理，并如实记录。岗位是职责分工，实际运行方式以执行记录为准。汇总职责可由已有入口承担。

**从已有岗位扩编。** 可直接说「用 $agent-team:new-agent 保留调研岗位，增加分析和设计两个平级岗位。复用证据格式，分别考核，再用同一份样本做一次联合验收。只在本地出稿」。新业务仍从目标和样稿开始。多部门达标后才用 `$agent-team:boss` 做跨部门统筹。

将目标、输入、统计口径、淘汰条件、输出样例和禁止动作写进 `工作规范.md`。在 `交接卡.md` 记录当前阶段、执行入口、已通过的证据、未解决的问题和恢复办法。用一份缺链接的坏稿和一份合格稿验证检查，再用 5 个正例、5 个反例做独立考核。考生不看答案。

<a id="feishu"></a>

## 3 · 可选交付渠道一 · 飞书

### 离线生成两种卡片

```sh
F="$S/feishu"
python3 -B "$F/scripts/feishu_cards.py" "$F/assets/cards/digest.json" > "$DEMO/digest-card.json"
python3 -B "$F/scripts/feishu_cards.py" "$F/assets/cards/report.json" > "$DEMO/report-card.json"
python3 -m json.tool --no-ensure-ascii "$DEMO/digest-card.json"
```

输出为飞书卡片 JSON。第一份有三个板块，只展开第一组。第二份是五段复盘。命令不登录、不上传、不发送。样例链接仅演示格式。

| 输入 | 怎么填写 |
| --- | --- |
| 两种卡片共用 | `layout` 选 `digest` 或 `report`。`issue` 是稳定的期次标识，`title` 是标题。 |
| [资讯卡](../plugins/agent-team/skills/feishu/assets/cards/digest.json) | `period` 写实际区间。`lead.title` 和 `lead.summary` 写导读。`sections[]` 每组有唯一 `name`、计数单位 `unit`、说明 `note` 和 `items`。空组仍标出原因。 |
| 资讯条目 | 必填 `title`、`summary` 和至少一条 `links[]`，每条含 `label`、HTTPS `url`。`metric` 和 `details` 可选。先在上游完成排序和去重。`qa: true` 只显示追问提示。 |
| [复盘卡](../plugins/agent-team/skills/feishu/assets/cards/report.json) | `period`、`recent`、`week`、`coverage`、`next` 各为含 `title` 和 `summary` 的对象。分别写区间变化、最新内容、周期趋势、缺口和建议。PDF 由业务项目另行生成。 |

**配图**。如需给资讯样例第一条加图，将以下对象放到 `sections[0].items[0].image`。假键仅供离线预览。实际交付前要单独获准上传并换成真实图片键。

```json
{
  "key": "img_mock_01",
  "issue": "sample-01",
  "kind": "screenshot",
  "source": "https://example.org/posts/1",
  "width": 1280,
  "height": 720
}
```

`kind` 可选 `screenshot`、`original` 或 `cover`。`source` 必须匹配同条原链，期次一致，尺寸为 16:9。可用 `python3 -B "$F/scripts/feishu_cards.py" --fit source.png output.png` 等比缩放并留白到 1280×720，目标文件必须不存在。无合格配图时保留文字。生成器默认按 27,500 字节控制卡片，超出先尝试去图，仍超出则报错。详见[排版规则](../plugins/agent-team/skills/feishu/references/delivery-ui.md)。

### 从预览到本人私聊

以下为[随包接入说明](../plugins/agent-team/skills/feishu/references/feishu.md)和既有试验使用的配置示例。按当前租户后台确认权限，逐项启用。仓库没有替你部署常驻飞书服务。

| 要做的事 | 需要配置和检查 |
| --- | --- |
| [机器人发信](https://open.feishu.cn/document/server-docs/im-v1/message/create) | 使用指定应用，示例权限 `im:message:send_as_bot`。发布范围先限本人。图片和附件另核素材权限，缺权限时先做文字预览。 |
| [接收私聊](https://open.feishu.cn/document/server-docs/im-v1/message/events/receive) | 示例事件 `im.message.receive_v1` 和权限 `im:message.p2p_msg:readonly`。启动接收程序并核对已发布配置。本人发送短时配对码，逐项匹配应用、身份和私聊。 |
| [补查历史](https://open.feishu.cn/document/server-docs/im-v1/message/list) | 另行授权。既有试验使用 `im:message:readonly`，权限名称含群聊。程序只读已绑定私聊的授权时间段。没有权限就报告缺口。 |
| [审批或写入](../plugins/agent-team/skills/feishu/references/cards-and-tasks.md) | 分开验证决策人、期次、事项、回执和执行权限。先用副本。不把普通按钮离线点击当成已记录的决定。 |

真实用法可以先说「用 $agent-team:feishu 检查我现有机器人的配置，先列出缺项，不发送」。需要实测后，再明确允许的收件人、份数、有效期和恢复办法。私聊提问先问一道可以复算的问题，再省略主语追问。关联原消息和本期快照，核对是否各答一次。

<a id="wecom"></a>

## 4 · 可选交付渠道二 · 企业微信

先用[合成样例](../plugins/agent-team/skills/wecom/assets/runtime/sample.json)做本地预览。

```sh
W="$S/wecom"
node "$W/scripts/preview.mjs" "$W/assets/runtime/sample.json"
```

末行应有 `items=2`、`links=2`、`image=false` 和 `sha256`。变更正文或图片后重新预览。真实试送用最终预览的完整摘要核对内容。

| 字段 | 模板约束 |
| --- | --- |
| `bot`、`title`、`issue` | 显示名、标题、期次。期次最多 80 个字符，以英文字母或数字开头，可含点、下划线和连字符。同一期重试沿用原值。 |
| `parts` | 1–6 个非空数组，每个数组是一段，渲染后每段至多 4,000 字节。 |
| `id`、`title`、`body`、`urls` | 条目编号以英文字母开头，最长 32 位，全稿唯一。标题和正文用纯文本，至少一条 HTTPS 原链放在 `urls` 中。 |
| 可选图片 | 在预览命令末尾附上 PNG 路径。最多 512 KiB。实际发送顺序为速览图、编号正文。 |

需要本机模拟配对与收件时，在独立副本安装依赖。`npm ci` 可能访问 npm，测试使用模拟数据与本机连接。

```sh
cp -R "$W/assets/runtime" "$DEMO/runtime"
(
  cd "$DEMO/runtime" &&
  npm ci --ignore-scripts --no-audit --no-fund &&
  npm test &&
  python3 -B test_model.py
)
```

- **限时试送**。按[本机运行说明](../plugins/agent-team/skills/wecom/references/run.md)选择 `deliver` 或 `chat`。先检查同一机器人是否已有连接。`--ai` 需要可用的 Codex 登录和处理授权，`--mac` 需单独批准本机补读。两者分开测试。
- **云端模板**。`node "$W/scripts/init.mjs" "$DEMO/wecom-module"` 在新目录生成模块和日程说明。实际部署还需私有服务、数据库、独立 `WC_KEY`、可信身份校验 `verifiedRole` 和已验收报告读取逻辑 `readApproved`。详见[接入要求](../plugins/agent-team/skills/wecom/references/production.md)和[日程](../plugins/agent-team/skills/wecom/references/schedules.md)。本例的私聊授权不覆盖群发和审批。

<a id="operations"></a>

## 5 · 上线、排障与停用

1. **先试一轮**。明确时区、开始取数时间、目标送达时间、唯一发送人和失败处理。授权后用一次性触发重新取数，核实成稿、回执、实际可读性和份数，撤下临时任务。获准正式启用后再检查下次运行时间。
2. **只推送不收件**。查接收程序、权限、已发布版本、事件订阅、本人绑定、回复去向和回执。群通知地址只解决群推送。
3. **掉线后补收**。飞书以本人授权起点、历史窗口和上次完整扫描位置为界。分页未读完不推进进度。云端和本机共用防重记录，发送结果不明先对账。企业微信完全离线时未入队的消息可能无法补回。[飞书补收](../plugins/agent-team/skills/feishu/references/reliable-inbox.md) · [企微恢复](../plugins/agent-team/skills/wecom/references/recovery.md)
4. **关机与续期**。区分云端任务已排期、监听在线、令牌可续和本人实收。独立验证关机投递、关机提问、跨期续接。不要把本机登录后的补答当成关机时实时回复。[飞书云端运行](../plugins/agent-team/skills/feishu/references/cloud-operations.md)
5. **停止与回退**。先暂停本项目触发和监听，确认在途任务已经结束，再按授权解除绑定、撤回临时权限、清理专用凭据。保留必要的脱敏回执与防重记录。不要把密钥、聊天或正式报告提交到仓库。

[运行离线自检和基准测试 →](tests.md)

## 事件唤醒配置

按[接入说明](../plugins/agent-team/skills/collaborate/events.md)完成无数据握手和禁发演练。验证无人值守发起岗能调用同一入口，逐次对齐事件与下游实际启动。接收岗不设置轮询，外发单独验收。
