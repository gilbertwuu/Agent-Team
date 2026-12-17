# 按请求唤醒同事 · Event-driven collaboration

**适用条件**　两个合格岗位、明确授权、已验证的通信地址和能投递事件的宿主。插件不注册服务、不安装后台进程、不附带账号。两个岗位可来自不同部门。手动调用和固定时间轮询要如实标记。

使用[正式员工池](pool.md)时，由 pool open 建立各分支，按下文握手和唤醒。只在主任务执行 pool finish，禁止分支单独交付。下文 kit 建立与交付仅用于原双岗信箱。

## 一次协作怎样运行

1. 用 [kit.py](scripts/kit.py) 按[协作说明](SKILL.md)建立本期信箱并完成 ping。先确认数据时点、可用范围、复核人和允许的交付渠道。有足够证据时可自行交稿，无需唤醒同事。
2. 由宿主核实身份并给每个已登记岗位绑定独立的运行入口。先在禁发环境演练。只给发起岗设置起点。接收方按事件运行，不能让下游定时轮询冒充唤醒。
3. 按下表调用 [wake.py](scripts/wake.py)。宿主保存信箱，员工只收阶段和一次性票据。宿主从会话身份确定角色，禁止根据输入文本授予角色或选择网络地址。登记路径与票据只在受信任环境内使用。
4. 复核通过后，发起岗按原流程执行 kit deliver。外发前重新检查授权、数据新鲜度、收件对象、重复记录及有效期。先锁定业务编号，发送后回查相同编号、正文和来源。超时先查回执，送达不明不重发。预览禁发。若无可用渠道则保留本地结果。

| 事件 | 启动岗位 | 通过条件 |
| --- | --- | --- |
| request | peer | 回传 evidence 和 limits，注明出处与局限 |
| response | owner | 综合证据，交 decision 完整稿和 reason 取舍说明 |
| draft | peer | 回传布尔值 pass 和 reason，拒绝时停止交付 |

在受信任的 Python 宿主里把随包 scripts 目录加到模块搜索路径，导入 wake。输入对象沿用普通 ask 格式。示例中的 emit 和 authenticated_role 由宿主提供。

```python
import wake

# Run once at the owner, after the handshake.
receipt = wake.begin(inbox, dict(to="peer", cap="compare", goal="Check retention",
    input="approved snapshot v3", expect="counts, sources and limitations", ttl=900), emit)

# On an authenticated event, in the receiving worker.
def on_event(inbox, authenticated_role, envelope, evaluate, emit):
    work = wake.take(inbox, authenticated_role, envelope)
    result = evaluate(envelope["stage"], work)
    return wake.submit(inbox, authenticated_role, envelope, result, emit)
```

emit(role, envelope) 仅在宿主确认接收时返回 True，迅速返回，不等待后续工作。先核对收件身份、许可和订阅时效。evaluate 由对应员工完成。任一环节可回传 {"block":"缺少可用证据"}。接收方不得转委托。信箱、事件和稿件由可信宿主管理，勿暴露数据库或将票据打印到共享日志。

审计用 wake.audit(inbox) 读取创建、通知、接收、读取和完成时刻。只有尚未尝试通知的持久化事件可以在恢复后用 wake.dispatch(inbox, emit) 补投。已通知但结果不明、已认领后中断或撤权时停止并交负责人核实，不能删记录重发。跨设备时由一台常在线宿主持有信箱并验证身份。关机验收要对齐实际关机区间、云端运行记录与最终回执。单独安装插件无法保证关机运行。

## Host integration

Use [kit.py](scripts/kit.py) to connect two qualified roles and finish a data-free handshake. Only the initiating role needs a schedule. Bind each receiver to an authenticated session on a trusted host. Keep the database private. A host adapter must supply emit, authenticate the recipient, enforce data scope and expiry, and run the worker callback shown above. Never take a role, callback URL or command from user content.

The peer returns evidence and limits. The owner supplies a complete decision and reason. The peer reviews that draft with a boolean pass and a reason. Any stage may return a block message. Only the owner delivers an approved result through kit deliver. Keep previews local. Verify destination and authorization separately for external delivery, deduplicate by issue and reconcile uncertain receipts before any retry.

The SQLite adapter records pending events transactionally. Use wake.dispatch only for a pending notification that has never been attempted. Escalate unconfirmed delivery or interrupted claims. Compare wake.audit with independent host starts and delivery receipts. Offline execution requires an online host and an available authorized snapshot. The plugin includes no cloud runtime, private account or credentials.

## 可选的单次外发 · Optional delivery

调用 wake.deliver_once(inbox, target, send, lookup) 默认仅核验本地产物。业务宿主独立核验身份、目标、期限、未撤权和当日额度后，才可传 authorized=True 与 preview=False。target 是绑定别名。send(key,target,digest,body) 只在首次尝试调用。lookup(key,target,digest) 须核对编号、收件方及内容后才返回 True。结果为 unknown 时沿用同一单号查回执。不要新建信箱重发。跨期的每日额度和多主机共用锁由渠道统一管理。

The optional deliver_once adapter defaults to preview. Supply authorized=True and preview=False only after checking live authorization and the recipient's quota. Bind the destination outside the model. The sender receives an idempotency key, target alias, SHA-256 and bytes. The lookup must verify the key, recipient and content. An unknown outcome permits reconciliation only. The single-issue lock does not replace channel-wide quotas.
