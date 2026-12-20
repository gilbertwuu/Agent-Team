# Field observations and reproducible tests

[English home](../README.en.md) · [简体中文](tests.md) · [Setup](setup.en.md)

The field observations describe configured projects. The public repository provides the plugin, synthetic fixtures and a local benchmark. Production collectors, accounts, raw conversations and private acceptance records are excluded.

<a id="team"></a>

## v1.14.1 · Public handoffs

One authorized Feishu run on the 1.14.0 engine recorded five decisions and one successful directory lookup. Seven delivery receipts covered three parallel requests, three replies and one final answer. This verifies a single parallel round. An isolated run used a real model with simulated delivery to check onward delegation. Live multi-hop delivery remains unverified. Version 1.14.1 adds regression coverage and clarifies the instructions without changing that engine.

Run these checks from the repository root in the [configured environment](setup.en.md#team). The local suites use synthetic fixtures and simulated delivery.

```sh
python3 -B -m unittest discover -s tools
(
  cd plugins/agent-team/skills/collaborate/tests || exit 1
  for suite in collaboration.py network_test.py employee_rules_test.py migration.py; do
    python3 -B "$suite" || exit 1
  done
)
```

## v1.11.0 · Staffing

Run `python3 -B -m unittest discover -s tools` from the repository root. The 66 local checks include 12 new synthetic tests for staffing, concurrency, expiry, revocation, ordering, exact draft review and one final result. The event sink is local. These checks do not establish live cloud delivery or uptime.

## v1.10.0 · Event-driven handoffs

Run `python3 -B -m unittest discover -s tools` from the repository root. The 54 offline checks use synthetic inputs. They cover six-stage routing, eligibility, identity, delivery locks, interrupted notifications, replay, revocation and rejection. The event test starts three separate Python processes. It uses fixture responses and no hosted models.

A separate private deployment ran a power-off trial. Its first attempt could not access the configured entry point. After an adapter change, the initiator started 4 minutes 18 seconds late. The three event-to-start delays were 6.26, 9.91 and 16.53 seconds. The recipient confirmed one card before the computer restarted. This is a single field observation on a separately configured host. The public package contains no private data, hosting or delivery credentials.

<a id="workflow"></a>

## v1.8.0 · Direct invocation and handoffs

We checked that a fresh Codex CLI 0.153.4 installation using the marketplace manifest listed all 11 skills as enabled. From the repository root, run the offline checks with Python 3.9+. They leave business data untouched.

```sh
python3 -B tools/test_workflow.py
python3 -B plugins/agent-team/skills/new-agent/scripts/route.py resume --passed sharpen equip
python3 -B plugins/agent-team/skills/new-agent/scripts/route.py resume --passed sharpen equip guard --return-to clone
```

[Seven test groups](../tools/test_workflow.py) cover entry points, files, legacy links, prerequisites, pauses, detours and organizational requirements. Expect `confirm / guard`, then `open / clone`. The helper advises on supplied checkpoints only. It cannot approve work, invoke a model or activate a service.

For an additional conversational test, type `new agent` in an empty workspace. Expect one question if no task was specified. After a sample passes, invoke `$agent-team:guard` directly, leave one check unfinished and resume the role. It should return to the missing check and leave production scheduling off.

## Can three roles deliver together?

In one local briefing trial, three separate sessions submitted work. A program combined all three submissions and a coordinating session reviewed the result. The figures below summarize one batch with identifying details removed.

| Check | Observation |
| --- | --- |
| Independent assessment | The video and newsletter roles each scored 10/10 on blind tests. They also passed 30 and 29 offline checks respectively. |
| Division of work | Three collection processes covered 8 social accounts, 6 video channels and 2 newsletters. Collection took about 15 seconds. All three processes overlapped for 1.58 seconds. Model concurrency was not measured. |
| Review and traceability | All 14 entries were traceable, comprising 8 topics, 5 videos and 1 article. The original role's top eight matched its standalone run on order, values, titles, summaries and links. |
| Deduplication | The live batch had no confirmed cross-platform duplicate. Replaying a historical interview merged its video and article into one item with both links. |
| Recovery exercises | Removing the social, video or newsletter role in isolation left 6, 9 or 13 entries with an explicit gap. Removing all three blocked output. Recovery saved a separate 14-entry issue, retained the partial draft and created no extra copy on rerun. |
| Timing | About 145 seconds from collection cutoff to first local draft, including initial setup. The session initiated the run. Live delivery was excluded. Exact model usage was unavailable. |

One useful failure came from the video role. It passed the written assessment but its first independent run left an incomplete source identity record and repeated punctuation. After correction, a fresh session ran again. This is why the workflow tests knowledge, independent execution and joint delivery separately.

<a id="comparison"></a>

## Compare one agent with a team

Give both runs the same material, cutoff, tools and acceptance criteria. Evaluate outputs blind against the same rubric. Record elapsed time to acceptance, omissions, incorrect merges, traceable sources, revisions, minutes of human intervention and any available model usage. Repeat with tasks of varying difficulty and keep failures. Preserving one role's ranking alone cannot establish time savings.

## How long did live replies take?

Two separate Feishu trials each started with one live question. The local receiver then stopped, a contextual follow-up arrived, and the worker recovered it from chat history after resuming. Timing runs from the question to Feishu creating the reply, including the wait for recovery.

| Project | Live | Recovered | Check |
| --- | ---: | ---: | --- |
| Multi-source briefing | 19.6 s | 22.7 s | Identified two previously discussed videos, computed the view difference and returned both links. No duplicate after rescanning. |
| Analytics review | 20.8 s | 51.8 s | Resolved the previous subject, computed its share and flagged missing evidence. |

Each of the four questions received one reply. These short interruptions do not measure device display latency, extended shutdowns, uptime or live WeCom performance. Local tests never invoke these private conversations.

## Reproduce local timings

From the repository root, run the following command. It needs no network, account or messaging access. It prints the results and removes its temporary workspace.

```sh
python3 -B tools/benchmark.py
```

[Script](../tools/benchmark.py) · [Raw samples](benchmark.json) · [Plugin under test, v1.7.0](https://github.com/gilbertwuu/Agent-Team/tree/v1.7.0/plugins/agent-team)

The test machine ran macOS 26.7.2 on an Apple M5 Pro with Python 3.14.0 and Node.js 22.23.2. The four commands run in rotating order for three warm-up rounds followed by 30 measured rounds. Each invocation starts a fresh process. Timing includes startup, input reads, computation and capturing stdout. Workspace creation, validation and statistics are outside the timer. The median averages sorted samples 15 and 16. Nearest-rank P95 uses sample 29.

| Key | Fixture and validation | Median | P95 |
| --- | --- | ---: | ---: |
| `layout` | 1 department, 3 roles, passing check with all names | 49.72 ms | 50.37 ms |
| `digest` | 3 panels, only the first expanded | 30.81 ms | 31.40 ms |
| `report` | 5 analytics sections | 30.38 ms | 31.20 ms |
| `wecom` | 2 items, 2 links, 2 message parts | 32.26 ms | 35.27 ms |

These small fixtures do not measure model inference, network operations, end-to-end report generation or throughput at scale. Results vary with versions and system load.

## Reproduce functional checks

```sh
S="$PWD/plugins/agent-team/skills"
python3 -B "$S/feishu/scripts/test_cards.py"
for suite in cloud watch failover recovery; do
  node "$S/feishu/scripts/test-$suite.mjs" || break
done
node "$S/wecom/scripts/preview.mjs"
node "$S/wecom/scripts/test-production.mjs"
node "$S/wecom/assets/cloud/check.mjs"
```

All 7 Feishu Python tests and 4 Node suites passed, covering layout order, invalid images, size limits, authorization, duplicate events, recovery and concurrent claims. Without Pillow the image-processing test is skipped. The WeCom preview, simulated production workflow and mock cloud check passed. An isolated copy following the [setup guide](setup.en.md#wecom) passed another 12 Node tests and 3 Python tests. These simulations use no live bot.
