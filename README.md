# Agent Team

把一项重复工作交给 AI，从第一份试稿开始，逐步建立岗位、考核标准和交付流程。

比如，你希望每天早上收到一份行业简报。先让一位 AI 员工整理你提供的文章，检查它能否保留原链、合并重复内容、标出缺失信息。等样稿合格，再决定是否接入飞书或企业微信、是否定时发送。增加视频来源时，可以新设一个平级岗位，由部门统一出稿。

**[下载安装包](https://github.com/gilbertwuu/Agent-Team/releases/latest) · [查看技能源码](plugins/agent-team/skills) · [查看目录示例](plugins/agent-team/skills/new-agent/references/layout.md)**

## 安装到 Codex

在支持插件命令的 Codex CLI 里运行以下两条命令。

```sh
codex plugin marketplace add gilbertwuu/Agent-Team
codex plugin add agent-team@gilbertwuu
```

如果当前版本没有这些命令，可从 [Releases](https://github.com/gilbertwuu/Agent-Team/releases) 下载 `agent-team-1.7.0.zip` 并解压。让支持读取本地文件的 AI 工具打开解压目录里的 `skills/new-agent/SKILL.md`，按需读取同目录的附件。请保留完整目录，在另一个文件夹里开展业务。

## 第一次使用

在新对话中输入下面这段话，再按提示提供材料。

> 用 $new-agent 帮我建立一名行业简报员工。第一轮我会提供三篇文章，请先和我确认简报给谁看、怎么判断合格。暂不联网、不定时、不发送。

可以故意提供两篇讲同一件事的文章，检查试稿能否合并成一条，同时保留两个来源。下一次换一组新材料，检验员工能否独立完成。

| 想做什么 | 使用入口 | 可以这样说 |
| --- | --- | --- |
| 创建、培训或扩编员工 | [`$new-agent`](plugins/agent-team/skills/new-agent/SKILL.md) | 把视频搜集拆成独立岗位，沿用已确认的质检标准。 |
| 检查团队进展 | [`$boss`](plugins/agent-team/skills/boss/SKILL.md) | 根据交接记录，列出已交付、未通过和需要我决定的事项。 |
| 飞书交付 | [`$feishu`](plugins/agent-team/skills/feishu/SKILL.md) | 为这份简报生成一张可折叠的图文样卡，图片放在标题上方，先不发送。 |
| 企业微信交付 | [`$wecom`](plugins/agent-team/skills/wecom/SKILL.md) | 先用示例数据预览私聊报告，列出真实接入还缺的条件。 |

## 从一名员工到多个部门

| 阶段 | 验收重点 |
| --- | --- |
| 0 · 明确需求 | 谁使用产出、能访问哪些资料、什么结果算合格 |
| 1 · 样本试跑 | 用授权样本走完一次取数、处理和交付 |
| 2 · 规范与考核 | 写下工作规范，用新样本检验独立执行能力 |
| 3 · 正式运行 | 核对收件人、发送时间和回执，确认后开启定时 |
| 4 · 扩编 | 同一业务增加平级岗位，继承流程，单独考核，部门统一质检 |
| 5 · 跨部门统筹 | 至少两个部门通过验收后，再汇总进展和待决事项 |

只需要一个岗位时，可以停在第 3 步。新岗位沿用方法，独立配置数据来源和授权。

## 运行条件与边界

- 搭建本地目录需要 Python 3.9 或更高版本。飞书和企业微信的部分演练使用带内置 SQLite 的 Node.js。本次离线测试使用 Node.js 22.23.2。
- 飞书支持 [16:9 图文晨报与复盘卡](plugins/agent-team/skills/feishu/references/delivery-ui.md)，另提供[断线补收演练](plugins/agent-team/skills/feishu/references/reliable-inbox.md)。企业微信可先按[运行说明](plugins/agent-team/skills/wecom/references/run.md)预览样稿。
- 安装不会创建机器人、启用定时任务或自动取得账号权限。私聊、审批、历史补收和关机运行都要在自己的环境中单独配置和验收。电脑关机期间需要独立在线的执行环境才能实时处理。
- 请把凭据、聊天记录、报告和员工工作目录留在自己的私有环境中。这个仓库只分发通用插件与示例。

## 离线自检

在仓库根目录执行。以下命令只运行随包示例和测试。

```sh
python3 -B plugins/agent-team/skills/feishu/scripts/test_cards.py
node plugins/agent-team/skills/feishu/scripts/test-recovery.mjs
node plugins/agent-team/skills/wecom/scripts/preview.mjs
```

插件格式与本地市场配置可参阅 [OpenAI 插件打包文档](https://developers.openai.com/plugins/build/plugins)。
