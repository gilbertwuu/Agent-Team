# Configuring Agent Team

[English home](../README.en.md) · [简体中文](setup.md) · [Tests and performance](tests.en.md)

<a id="team"></a>

## Multi-round collaboration in a Feishu group

1. New and cloned roles read the [shared rules](../plugins/agent-team/skills/new-agent/references/employee-basics.md) and their own role instructions before deciding whether to call `collaborate`. Assess each role and grant permissions separately. For existing roles, follow the [migration and rollback guide](../plugins/agent-team/skills/collaborate/migration.md). Inspect, rehearse in isolation and switch only when idle.
2. Use a trusted local host with file locking on macOS or Linux, Python 3.10+, the MCP Python SDK with FastMCP and an authenticated Codex CLI. Follow the [runtime guide](../plugins/agent-team/skills/collaborate/runtime.md). The public command is `$agent-team:collaborate`. Both packages use the stable internal card identifier `new-agent:collaborate`.
3. Connect the [group publisher](../plugins/agent-team/skills/feishu/public.md) to your authenticated host. Verify identities, group membership, access to sources and delivery receipts per role. Mention one owner in the authorized group. Check that handoffs are visible as they happen and only the owner replies to the original question. Installing the plugin does not connect a bot, change scheduled jobs or enable private chats.

The roster example below also supports the older mailbox workflow. Route each group task through a single entry point.

<a id="pool"></a>

## Staffing from the current roster

Try `new agent. Assess whether this topic deserves a video. Use the current team and show a plan only.` With no pending handoff, the bare command asks for the assignment. A pending handoff resumes at the earliest required checkpoint. No stage is skipped by staffing a task.

| Situation | Expected behavior |
|---|---|
| The owner already has enough evidence | Work alone. No messages or new seats. |
| The decision depends on past results | Ask the authorized report owner a specific question. Return the relevant figures, period, report location and limitations. The requester makes one recommendation. |
| Independent sign-off is required | Reserve a different reviewer. Collect evidence first and verify the exact final draft. |
| Nobody is available or qualified | Try an eligible alternative, wait or flag the gap. Consider training first. Only the user may approve a hire. |

**Local host integration.** In the trusted workspace run `python3 -B POOL list`, replacing POOL with the path to [pool.py](../plugins/agent-team/skills/collaborate/scripts/pool.py). Listing staff grants no access. The trusted host maintains a private `.agent-team-pool/policy.json` with a members array. For each verified employee supply a stable id, unique address alias, proof from kit.existing_proof, enabled, verified, available, request (permission to initiate), from (allowed senders), skills, scopes (purpose and data version), and until (Unix seconds). Only combine grants that are valid together. Keep the directory out of version control.

Send the same JSON on standard input to `python3 -B POOL plan`, then reserve and open only for an authorized run. For example, use `{"issue":"pilot-01","owner":"editor","scope":"pilot-v1","goal":"Evaluate a pilot","needs":["compare"],"review":null,"ttl":900}`. Supply a separate review capability in review when needed. The host checks identity, source access and the brief. Ping each branch without data, then submit the same goal and prefix input with scope and a newline. Complete evidence branches before the reviewer. Call finish once with issue and decision, or release with issue on cancellation. Close temporary host subscriptions and grants. Keep the original roles, records and schedules. See [the contract](../plugins/agent-team/skills/collaborate/pool.md) and the repository's tools/test_pool.py for an executable fixture.

The local helper has no listener, identity provider or outbound connection. Existing jobs stay unchanged. Cloud events, subscriptions and external delivery require a verified host and separate permission.

Start with a local draft. A team can deliver files without a bot. Enable scheduling or chat only when needed.

## Installation and requirements

- **Conversation.** Follow the [README](../README.en.md), open a new session and mention `$agent-team:new-agent`. If unavailable, check `codex plugin --help`, the [marketplace](../.agents/plugins/marketplace.json) name `gilbertwuu` and the [plugin](../plugins/agent-team/plugin.json) name `agent-team`. A file-capable assistant can also read the unpacked skills directly.
- **Examples.** Clone the repo and open its root in a macOS or Linux shell. Run the blocks below in order in **the same terminal**. With the release ZIP, start at the unpacked plugin root and replace the first line with `S="$PWD/skills"`. The repository's `tools/` and `docs/` are separate from the plugin ZIP.
- **Dependencies.** Workspace management uses Python 3.9+. Text cards use the standard library. For image processing, install Pillow in an isolated environment with `python3 -m pip install Pillow`. The Node examples were tested with Node.js 22.23.2. Some need `node:sqlite`. Workspace creation alone requires no Node installation.
- **Where settings live.** The manifest controls installation. Role instructions belong in your private project. Each card uses issue-specific JSON. Schedules, credentials and login sessions belong to the runtime. No global configuration file is required.

<a id="workspace"></a>

## 1 · Create a temporary workspace

This demonstration only creates folders and starter documents. `add` requires an existing root, so use `mktemp` first. For actual work, choose a private company directory.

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

The first call reserves a stable path for Research. The next adds peers and shared folders. The generated filenames stay in Chinese. The root index lists departments. Inside Product are the roster, team guidelines, shared capabilities and review area. Each role has its own rules, handoff, assessments and run records.

| Command | What it does |
| --- | --- |
| `add` | Updates the roster and navigation while preserving registered roles. Fill in the starter documents yourself or with the assistant. |
| `check` | Reads structure, roster and links. A `PASS` covers layout only. |
| `sync` | Rebuilds generated navigation from the roster when missing or outdated. Investigate path conflicts first. |
| `org` | After approval and stage 5 review, supply `--evidence` for each department. The script checks for a nonempty file. Review its contents separately. See [layout rules](../plugins/agent-team/skills/new-agent/references/layout.md). |

<a id="team"></a>

## 2 · Define the handoffs

Work backwards from the decision. Adapt this brief to your own project.

> Friday's review must choose the first onboarding step to redesign. Deliver a local proposal, a prototype draft and a validation plan. Only use this round's anonymized interviews and conversion table. Confirm roles and execution mode before starting. Do not activate services.

| Owner | Required input and output | When evidence is insufficient |
| --- | --- | --- |
| Research | Use anonymized interviews. Cite the source and counterexamples for each problem. | Flag missing evidence. Never invent a quote. |
| Analysis | Use the matching conversion table. Show drop-off by step, denominator and cohort. | Separate mismatched periods or cohorts. Flag invalid comparisons. |
| Design | Wait for both handoffs. Link each change to evidence and propose a test. | Return specific conflicts for review. Leave decisions to the owner. |
| Review | Check versions and gaps in all three submissions. Deliver one accepted proposal with references and open questions. | Record the issue, owner and retest condition. Review affected sections again. |

**Connect the roles.** Assign one shared run ID such as `onboarding-01`. Each role writes to its own run directory. Record the run, owner, input version, output path, gaps and next recipient in every handoff. The reviewer reads only the current round. Wait for missing work or disclose the gap as agreed. Never silently substitute a previous draft.

**Parallel or sequential.** Research and Analysis can run together if the host supports independent tasks. Queue conflicting access to shared accounts. Design waits for both inputs. With only one session, agree on sequential execution and record the actual mode. An existing role can coordinate review.

**Expand an existing role.** Try “Use $agent-team:new-agent to keep Research and add Analysis and Design as peers. Reuse the evidence format. Assess each role, then run a joint trial on the same inputs. Deliver locally.” Start unrelated work with a fresh brief. Use `$agent-team:boss` for cross-department coordination once teams qualify.

Use `工作规范.md` for the goal, inputs, metrics, rejection rules, output example and prohibited actions. Keep the stage, entry point, evidence, gaps and recovery steps in `交接卡.md`. Check one bad draft and one good one. Test on five positive and five negative examples, keeping the answer key away from the session being tested.

<a id="feishu"></a>

## 3 · Optional delivery via Feishu

### Generate two cards locally

```sh
F="$S/feishu"
python3 -B "$F/scripts/feishu_cards.py" "$F/assets/cards/digest.json" > "$DEMO/digest-card.json"
python3 -B "$F/scripts/feishu_cards.py" "$F/assets/cards/report.json" > "$DEMO/report-card.json"
python3 -m json.tool --no-ensure-ascii "$DEMO/digest-card.json"
```

These commands produce card JSON. Only the first of the three digest sections is expanded. The analytics card has five sections. The samples use placeholder links. No login, upload or delivery occurs.

| Input | Fields |
| --- | --- |
| Both cards | `layout` is `digest` or `report`. Keep `issue` stable for one edition. `title` is the heading. |
| [Digest](../plugins/agent-team/skills/feishu/assets/cards/digest.json) | `period` describes the actual interval. `lead.title` and `lead.summary` introduce the issue. Each entry in `sections[]` needs a unique `name`, count unit `unit`, `note` and `items`. Explain empty sections. |
| Digest item | Provide `title`, `summary` and one or more `links[]` with `label` and HTTPS `url`. Optional fields include `metric` and `details`. Sort and deduplicate upstream. `qa: true` only shows a hint. |
| [Analytics card](../plugins/agent-team/skills/feishu/assets/cards/report.json) | `period`, `recent`, `week`, `coverage` and `next` each need `title` and `summary`. Cover changes, recent work, trends, gaps and next steps. Generate any PDF separately in your project. |

**Images.** Add the following object as `sections[0].items[0].image` in the digest example. The placeholder key is for local testing only. An authorized uploader must supply the real image key for delivery.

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

Allowed values for `kind` are `screenshot`, `original` and `cover`. Match `source` to a link in the same item, use the same issue ID and a 16:9 image. Run `python3 -B "$F/scripts/feishu_cards.py" --fit source.png output.png` to fit the image on a 1280×720 canvas. The destination must be new. Invalid images are omitted. Above its default 27,500-byte budget the builder retries without images, then fails if still oversized. See [layout details](../plugins/agent-team/skills/feishu/references/delivery-ui.md).

### Move from preview to a private chat

These are examples from the [integration guide](../plugins/agent-team/skills/feishu/references/feishu.md) and previous trials. Check your tenant's current settings before granting access. The repository does not deploy a persistent Feishu worker.

| Feature | Configuration and checks |
| --- | --- |
| [Send as bot](https://open.feishu.cn/document/server-docs/im-v1/message/create) | Use a dedicated app. Example scope `im:message:send_as_bot`. Initially restrict visibility to yourself. Check media permissions separately or start with text. |
| [Receive messages](https://open.feishu.cn/document/server-docs/im-v1/message/events/receive) | Example event `im.message.receive_v1` and scope `im:message.p2p_msg:readonly`. Start the receiver, verify the published settings and pair with a short-lived code. Verify the app, person and chat. |
| [Read history](https://open.feishu.cn/document/server-docs/im-v1/message/list) | Authorize separately. A prior trial used `im:message:readonly`, which includes group access. Restrict queries to the bound private conversation within the approved interval. Report gaps when access is missing. |
| [Approvals or writes](../plugins/agent-team/skills/feishu/references/cards-and-tasks.md) | Verify the decision maker, issue, action, receipt and permission to write. Test on a copy. Treat an offline button click as unconfirmed until recorded. |

Start with “Use $agent-team:feishu to check my bot settings. List missing configuration only. Do not send anything.” For a live trial, specify recipients, counts, expiry and rollback. Ask a question with a checkable answer, then a follow-up that depends on it. Match each reply to the original message and the issue snapshot.

<a id="wecom"></a>

## 4 · Optional delivery via WeCom

Preview the [synthetic example](../plugins/agent-team/skills/wecom/assets/runtime/sample.json) locally.

```sh
W="$S/wecom"
node "$W/scripts/preview.mjs" "$W/assets/runtime/sample.json"
```

The last line should include `items=2`, `links=2`, `image=false` and `sha256`. Preview again after edits. Use the full final hash for an authorized trial.

| Field | Template constraints |
| --- | --- |
| `bot`, `title`, `issue` | Display name, heading and issue ID. Use up to 80 ASCII letters, digits, dots, underscores or hyphens, starting with a letter or digit. Keep the ID for retries. |
| `parts` | 1–6 nonempty arrays, one per message part. Maximum 4,000 bytes per rendered part. |
| `id`, `title`, `body`, `urls` | Give each item a unique ID starting with an ASCII letter, up to 32 characters. Use plain text and supply at least one HTTPS link separately in `urls`. |
| Optional image | Append a PNG path to the preview command. Maximum 512 KiB. The preview image precedes numbered text. |

Use an isolated copy for local simulations. `npm ci` may access the npm registry. Tests use synthetic data and local connections.

```sh
cp -R "$W/assets/runtime" "$DEMO/runtime"
(
  cd "$DEMO/runtime" &&
  npm ci --ignore-scripts --no-audit --no-fund &&
  npm test &&
  python3 -B test_model.py
)
```

- **Time-limited trial.** Follow the [runtime guide](../plugins/agent-team/skills/wecom/references/run.md) for `deliver` or `chat`. Check for an existing bot connection first. `--ai` requires a working Codex login and approval to process the data. `--mac` requires separate permission to read local history. Test them separately.
- **Cloud template.** `node "$W/scripts/init.mjs" "$DEMO/wecom-module"` creates a new folder with the module and schedule examples. Deployment requires a private service, database, separate `WC_KEY`, trusted `verifiedRole` and a `readApproved` adapter. See [deployment](../plugins/agent-team/skills/wecom/references/production.md) and [scheduling](../plugins/agent-team/skills/wecom/references/schedules.md). Private chat authorization excludes group sends and approvals.

<a id="operations"></a>

## 5 · Operate, troubleshoot and stop

1. **Try one run.** Agree on time zone, collection start, target delivery, sender and failure handling. Authorize a one-time trigger, collect fresh data, verify the output, receipts, readability and count, then remove the trigger. Check the next run after enabling recurrence with approval.
2. **Sending works but replies fail.** Check the listener, permissions, published version, event subscriptions, binding, destination and receipts. A group webhook alone cannot receive private questions.
3. **Recover after disconnection.** Respect the approved start, retention window and last complete Feishu scan. Avoid advancing past incomplete pages. Share deduplication records between cloud and local workers. Reconcile uncertain sends. WeCom messages never queued during an outage may be lost. See [Feishu recovery](../plugins/agent-team/skills/feishu/references/reliable-inbox.md) and [WeCom recovery](../plugins/agent-team/skills/wecom/references/recovery.md).
4. **Power-off and renewal.** Check scheduling, an active listener, credential renewal and actual receipt separately. Test delivery, questions while powered off and renewal across periods. A reply after login only proves recovery. See [cloud operations](../plugins/agent-team/skills/feishu/references/cloud-operations.md).
5. **Stop safely.** Pause the project's triggers and listeners. Wait for in-flight work, then unbind, revoke temporary permissions and clear dedicated secrets as authorized. Keep the necessary redacted receipts and deduplication records. Never commit secrets, chats or private reports.

[Run the local checks and benchmarks →](tests.en.md)

## Event-driven peers

Use the [adapter contract](../plugins/agent-team/skills/collaborate/events.md). Run a no-send rehearsal, confirm the initiating task can call the same entry point unattended and compare each event with a separate worker start. Keep polling disabled for the receivers. Test delivery separately.
