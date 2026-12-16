# Agent Team

[简体中文](README.md) · **English**　 |　[Download](dist/agent-team-1.8.0.zip) · [Setup](docs/setup.en.md) · [Tests and benchmarks](docs/tests.en.md) · [Source](plugins/agent-team/skills)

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

Alternatively, unpack [agent-team-1.8.0.zip](https://raw.githubusercontent.com/gilbertwuu/Agent-Team/main/dist/agent-team-1.8.0.zip) intact and ask a file-capable assistant to read `skills/new-agent/SKILL.md`. Use a separate private workspace. See the [setup guide](docs/setup.en.md). The bundled instructions, sample copy and some generated filenames are in Chinese. You can ask for the work product in English.

Try this in a new conversation.

> Use $agent-team:new-agent to set up a user researcher for an onboarding redesign. I'll provide three anonymized interviews. First agree on what a good draft looks like. Draft locally in English, cite each finding and separate hypotheses. No browsing, scheduling or sending.

**How do you judge the first draft?** Have two interviewees describe the same obstacle and a third disagree. Check that the draft combines the duplicate finding, keeps all three references and preserves the dissent. Assess the role on new material before adding analysis and design.

## Three layers, 11 independent skills

| Layer | Skills | Purpose |
| --- | --- | --- |
| User entry points | `new-agent` · `boss` | Start a job, resume it or review progress |
| Building and managing roles | `sharpen` · `equip` · `guard` · `schedule` · `clone` · `org` · `chief` | Define and assess a role, add peers, coordinate departments |
| Optional delivery channels | `feishu` · `wecom` | Verify recipients, follow-ups and recovery |

Start by typing **`new agent`**. You can also invoke any skill directly. The examples use the fully qualified names shown by Codex after installation. Type `$` to select a skill. When using the unpacked files, ask your assistant to read the `SKILL.md` linked in each heading. Keep the whole package together for shared instructions.

**The [handoff record](plugins/agent-team/skills/new-agent/references/workflow.md) keeps the work connected.** Suppose the sample passes on Monday and you use `guard` directly on Tuesday. When you resume the researcher on Wednesday, the entry point checks the evidence. If the fresh-session test is missing, it picks up there. Once all three checks pass, it asks about going live. Previewing a card never marks a role live.

### Layer 1 · User entry points

#### [new-agent · Create or resume](plugins/agent-team/skills/new-agent/SKILL.md)

Selects the next step from the project, role and handoff. In an empty conversation, `new agent` asks what to delegate. If this conversation has one clear unfinished setup, the same phrase resumes it. Resuming starts with the earliest missing requirement. A request to replicate a proven role leads to `clone`. You control each transition.

> $agent-team:new-agent Resume the product research role. Read the handoff, show what passed and identify the next check.

#### [boss · Check progress](plugins/agent-team/skills/boss/SKILL.md)

Uses existing records to identify deliveries, blockers, owners and pending decisions. Works for a single role too. Delegates cross-department reporting to `chief` only after organizational acceptance. A status check creates no roles, schedules or messages.

> $agent-team:boss What was delivered today? Where is evidence missing? List the decisions I need to make, with a reference for each.

### Layer 2 · Building and managing roles

#### [sharpen · 0 Define the job](plugins/agent-team/skills/sharpen/SKILL.md)

Use this when the request is still vague. Agree on the reader, sources, permitted actions, output and acceptance criteria one decision at a time. The result is a small trial brief in the conversation. No business folders or accounts are set up here.

> $agent-team:sharpen I want to understand where new users drop off. Help me decide what evidence to gather and how to judge a good analysis.

#### [equip · 1 Run a sample](plugins/agent-team/skills/equip/SKILL.md)

Use the agreed brief and authorized inputs to check source access, reproducible calculations and whether the recipient can open the result. Record a draft, evidence, runtime requirements and gaps. If automation matters, verify a separate one-time trigger.

> $agent-team:equip Use the three anonymized interviews I supplied. Make a local list of issues, cite each finding and flag missing evidence.

#### [guard · 2 Train and assess](plugins/agent-team/skills/guard/SKILL.md)

Turn the validated workflow into role instructions. Check rejection of a flawed draft and acceptance of a good one. A blind assessment uses five positive and five negative examples with a 9/10 threshold. A fresh session must also deliver independently. Record any missing check.

> $agent-team:guard Check whether a draft that omits counterexamples gets rejected. Prepare a blind test and keep its answer key separate.

#### [schedule · 3 Go live](plugins/agent-team/skills/schedule/SKILL.md)

Check trial and assessment records. Distinguish start time from delivery time. For scheduled work, authorize a one-time run, check the output, count, receipts and recovery plan, then decide separately on recurrence. Manual work can stop after verifying the entry point.

> $agent-team:schedule Review readiness to deliver by 10 a.m. every Friday. List missing checks without creating a schedule.

#### [clone · 4 Add peers](plugins/agent-team/skills/clone/SKILL.md)

Review a proven role's handoff to identify reusable methods and new work. A second independent role with the same goal forms a department. Assess each peer, then test handoffs, missing submissions and recovery together. Credentials, prior scores, private data and schedules stay with the original project.

> $agent-team:clone Keep Research. Add Analysis and Design as peers. Design should wait for both inputs. Deliver one proposal for the department.

#### [org · 5 Set up coordination](plugins/agent-team/skills/org/SKILL.md)

Check for at least two independent departments, each with two or more independent roles and verified deliveries. Define the management scope, departmental entry points and output locations. Rehearse reporting, quality checks and approvals in isolation. If prerequisites are missing, report gaps before registering a live scope.

> $agent-team:org Check whether Product and Content qualify for joint coordination. Cite the acceptance records. Read only.

#### [chief · Daily coordination](plugins/agent-team/skills/chief/SKILL.md)

After organizational acceptance, review current deliveries from registered departments. Produce a one-minute briefing, cross-team implications and up to three decisions within the 1,000-character brief limit. Flag missing submissions and verify execution separately from decisions.

> $agent-team:chief How would this week's redesign affect next week's video plan? Write a local brief and leave the schedule untouched.

### Layer 3 · Optional delivery channels

#### [feishu · Feishu](plugins/agent-team/skills/feishu/SKILL.md)

Build a collapsible digest with 16:9 images above headlines or a five-section analytics card with an optional PDF from the same snapshot. Configure group notifications, private chat, Q&A, history recovery and approvals separately. Preview locally before checking binding, permissions and receipt. Live replies while your computer is off require an independent online runtime.

> $agent-team:feishu Preview a collapsible digest. Put original screenshots above the matching headlines and retain source links. Do not send.

#### [wecom · WeCom](plugins/agent-team/skills/wecom/SKILL.md)

Prepare a private briefing with an optional overview image and numbered text. Check identifiers, links, message size and the content hash. Test pairing, delivery, follow-ups and recovery separately. Messages never queued during a complete outage may be missing.

> $agent-team:wecom Preview the two-part sample locally. Check links and part count, then list prerequisites for a live trial.

**Direct invocation.** The seven workflow skills are selected explicitly or read by the entry points to avoid accidental activation. You can inspect any stage. Missing evidence still needs to be supplied. Live sends, production schedules and writes require appropriate authorization. See [setup](docs/setup.en.md) and [workflow tests](docs/tests.en.md#workflow).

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

See [workflow checks](docs/tests.en.md#workflow) for v1.8.0 skill discovery and handoffs. The project trials and v1.7.0 timings below retain their original scope.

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
