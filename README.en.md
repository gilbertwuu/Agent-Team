# Agent Team

[简体中文](README.md) · **English**　 |　[Download](https://github.com/gilbertwuu/Agent-Team/releases/tag/v1.7.0) · [Setup](docs/setup.en.md) · [Tests and benchmarks](docs/tests.en.md) · [Source](plugins/agent-team/skills)

**Give several AI agents one goal. Divide the work, pass results between roles, and review the combined output against the original brief.** Agent Team is a Codex plugin. Start with one role, capture what works and add peers when the job calls for different responsibilities.

![One goal leads to coordinated research, analysis and design. The team reviews the combined work and returns gaps for revision before delivering a local file or a message.](docs/architecture.en.svg)

The roles in the diagram are examples. You can keep the entire workflow in a private workspace and **deliver a local file**. Feishu and WeCom are optional channels for notifications and follow-ups.

## How do several agents finish one job?

Suppose you're redesigning onboarding. At Friday's review you want to decide **which step to change first, why, and how to measure the effect**.

| Responsibility | Input | Handoff |
| --- | --- | --- |
| Research | Authorized interview notes | Where users get stuck, with quotes and references |
| Analysis | Conversion data for the same period | Drop-off by step, denominators and sample limitations |
| Design | Findings from both peers | A prototype, trade-offs and a way to test the change |
| Team review | All three contributions | One proposal ready for review, with open decisions |

What if interviewees complain about registration but the largest drop occurs on the permissions screen? Check whether the two sources describe the same cohort. Return missing evidence to its owner and preserve any disagreement. The proposal should show which changes have support and which still need an experiment.

**How does coordination work?** Each role gets its own inputs, instructions, output location and handoff record. A runtime that supports parallel tasks can run research and analysis together. Design waits for both. A single session can work sequentially with your agreement. The plugin supplies the workflow, workspace tools and delivery examples. Concurrency, scheduling and access to other tools depend on the host.

## What else can a team do?

| Shared goal | Possible division of work | Output |
| --- | --- | --- |
| Produce a video | Topic research → fact-checking → writing → editorial review | A sourced script and shot list |
| Prepare a software release | Requirements → development and testing → change review | Code changes, test results and release notes |
| Plan next week's content | Data checks → performance analysis → editorial recommendations | A review and an experiment plan |
| Follow an industry | Source monitoring → deduplication and verification → editing | [One briefing with source links](docs/briefing.en.svg) |

These are workflow examples. The plugin ships without project-specific collectors, accounts or running schedules. Try one role with your own material first.

## Start with a draft

Run these commands in a Codex CLI with plugin support. The installation was tested with `0.153.4`.

```sh
codex plugin marketplace add gilbertwuu/Agent-Team
codex plugin add agent-team@gilbertwuu
```

Alternatively, unpack [agent-team-1.7.0.zip](https://github.com/gilbertwuu/Agent-Team/releases/download/v1.7.0/agent-team-1.7.0.zip) intact and ask a file-capable assistant to read `skills/new-agent/SKILL.md`. Use a separate private workspace. See the [setup guide](docs/setup.en.md). The bundled instructions, sample copy and some generated filenames are in Chinese. You can ask for the work product in English.

Try this in a new conversation.

> Use $new-agent to set up a user researcher for an onboarding redesign. I'll provide three anonymized interviews. First agree on what a good draft looks like. Draft locally in English, cite each finding and separate hypotheses. No browsing, scheduling or sending.

**How do you judge the first draft?** Have two interviewees describe the same obstacle and a third disagree. Check that the draft combines the duplicate finding, keeps all three references and preserves the dissent. Assess the role on new material before adding analysis and design.

## Four entry points

| Skill | Use it for | Example request |
| --- | --- | --- |
| [`$new-agent`](plugins/agent-team/skills/new-agent/SKILL.md) | Setting up, training, resuming or adding roles | Add an analyst as a peer. Define what each role hands over and who checks it. |
| [`$feishu`](plugins/agent-team/skills/feishu/SKILL.md) | Feishu digests, reports and follow-ups | Preview a collapsible sample with the source image above each headline. |
| [`$wecom`](plugins/agent-team/skills/wecom/SKILL.md) | Private WeCom delivery | Preview a numbered briefing and list what's missing for a live trial. |
| [`$boss`](plugins/agent-team/skills/boss/SKILL.md) | Progress checks and cross-team reviews | Use the handoff records to list deliveries, blockers and decisions waiting for me. |

## From one role to several departments

| Stage | What to verify before moving on |
| --- | --- |
| [0 · Define the job](plugins/agent-team/skills/new-agent/references/sharpen.md) | Agree on the reader, allowed inputs and acceptance criteria. |
| [1 · Run a sample](plugins/agent-team/skills/new-agent/references/equip.md) | Process an authorized sample from collection through review and agreed delivery. |
| [2 · Train and assess](plugins/agent-team/skills/new-agent/references/guard.md) | Reject a bad draft and accept a good one. Score at least 9/10 on a blind test, then run independently in a fresh session. |
| [3 · Go live](plugins/agent-team/skills/new-agent/references/schedule.md) | Authorize one scheduled trial, verify receipt and message count, then decide whether to enable recurrence. |
| [4 · Add peers](plugins/agent-team/skills/new-agent/references/clone.md) | A second independent role sharing the same goal forms a department. Assess each new role and test the combined delivery. |
| [5 · Coordinate departments](plugins/agent-team/skills/new-agent/references/org.md) | At least two independent departments, each with two or more roles, must pass delivery checks before a cross-team trial. |

A solo role can stop at stage 3. Reuse working methods while keeping credentials, scores, private data and schedules separate.

## Day-to-day operations

**Project work.** Start from the last handoff. Check available inputs and assign independent tasks. Roles that need upstream results wait for them. Review the combined work against the original goal and return gaps to the responsible role. Save the accepted version, evidence and next step. This can be the end of a one-off project.

**Scheduled work.** In a [three-source briefing](docs/briefing.en.svg), roles collect approved material in advance. The team merges coverage, retains all links and ranks views separately from interactions. At 08:00 one sender delivers the issue and saves its snapshot and receipt. Optional Q&A uses the figures as delivered. Another workflow starts collecting analytics at 22:00 and delivers a summary and a PDF from the same checked snapshot.

## What to configure

| Goal | Prepare | First step |
| --- | --- | --- |
| Local draft | Sample, private folder, acceptance criteria | [Create and check a workspace](docs/setup.en.md#workspace) |
| Teamwork | Ownership, dependencies, acceptance criteria | [Set up handoffs and revisions](docs/setup.en.md#team) |
| Feishu digest or analytics card | Issue JSON, verified links and optional images | [Build both cards and check fields](docs/setup.en.md#feishu) |
| WeCom private chat | Issue ID, numbered items, sections and links | [Preview and check the hash](docs/setup.en.md#wecom) |
| Scheduling, Q&A and recovery | Verified recipient, runtime, receipts and appropriate permissions | [Operate, troubleshoot and stop](docs/setup.en.md#operations) |

A local job must wait for its computer to come back online. For delivery or Q&A while it is off, set up an independent runtime and test authentication, renewal and reconnection. Model, platform and cloud usage depend on your account and configuration.

## Measured performance

**Teamwork in the field** · In one trial, three roles submitted work independently. All **14 entries** in the combined draft were traceable. The original role's top eight matched its standalone results. The first local draft took about **145 seconds**, including initial setup. Simulating a missing role produced a draft with a gap notice. Removing all three blocked publication. [Read the trial and its limits](docs/tests.en.md).

**How much time does teamwork save?** We do not yet have a controlled comparison of one agent and a team on the same task. The numbers below cover individual operations. See [how to compare runs on the same inputs](docs/tests.en.md#comparison).

**Live Feishu chats** · Two separately configured projects each handled one live question and one follow-up during a disconnect. Live replies took **19.6 s and 20.8 s**. Recovered replies took **22.7 s and 51.8 s**, including the wait for recovery. Each question received one reply. Four observations cannot establish uptime or a guaranteed response time.

**Local commands** · Apple M5 Pro, 30 runs per bundled fixture, including process startup. Times exclude collection, model calls, image upload and network delivery.

| Operation | Median | P95 |
| --- | ---: | ---: |
| Check a three-role department | 49.72 ms | 50.37 ms |
| Build a Feishu digest | 30.81 ms | 31.40 ms |
| Build a Feishu analytics card | 30.38 ms | 31.20 ms |
| Preview two WeCom text parts | 32.26 ms | 35.27 ms |

[Reproduction steps](docs/tests.en.md) · [Raw timings](docs/benchmark.json) · [Benchmark script](tools/benchmark.py)

Keep credentials, chat history, source data and reports in a private workspace. Authorize test sends, write actions, listening and recurring delivery separately. See [OpenAI's plugin packaging guide](https://developers.openai.com/plugins/build/plugins).
