# ADR 0002 — Python Skill 调用证据与原 Run 续接

**状态：Proposed。** 关联 [Issue #4](https://github.com/odango-chan/ca-runtime-next/issues/4) 和 [Modify 语法实验 #3](https://github.com/odango-chan/ca-runtime-next/pull/3)。

## 背景

现行架构 §4.2 只允许 Postcondition 消费当前 Run 最近一次成功且经 Host 验证的 Observation。这个规则适合核验当前状态。Scheme C 的三个 Goal 还要证明同一 Run 内发生过哪些调用、调用产生了什么结果，以及前后结果是否匹配。把历史结果升级成当前状态会改变 Goal 的含义，强制补一个新读接口也会改变原流程的依赖。

## 提案

### 可信输入和 Capability

- Host 验证请求以及受信任的入口分类，再构造 SelectionEvent。三种 Modify 入口归入同一个事件族，各保留原来的 `entryKind`。最终事件名由 Host 入口与注册测试确定。
- 提供只读的 `ctx.subject.supi`。它由 Host 从已认证的 Invocation 投影，用于原来绑定 `context.supi` 的位置。Host 在授权时核对 SUPI、PSI 与会话 generation。业务关联键、恢复句柄与 Provider 事务由 Host 持有。
- Host 与 Skill 导入同一个注册请求类型。应从固定 Schema 得出该类型，或对字段、必填项、枚举、额外字段和格式约束实施等价检查。Capability/Callable/Evidence 继续使用 Owner/Provider 的规范导出，按对象身份绑定。未发布的请求类型和 Capability 导出是编码依赖。
- Modify 与 Release 中的 N1 解析映射为 Observation。Create 的 `SC.VALIDATE_SUBSCRIPTION` 即使名称像读操作，原映射也指出它可能创建会话壳，继续按具备副作用的调用处理，直到 Owner 证明其 Effect。Release 其余步骤按 Owner 合同确定分类。

### Postcondition 的两种证据

1. **当前状态。** 保留 `ctx.postcondition(check, observation=observed)`。Host 继续验证最新 Observation 在最近一次 Operation 后采样，Runtime 按 Observation epoch 拒绝陈旧的状态证明。
2. **调用历史。** 增加 `ctx.postcondition(check, evidence={...}, goal=True)`。映射键是 Check 参数名，值是当前 Run 的调用结果和所需 Owner 保证名。Runtime 根据内部记录解析参数，向纯 `@check` 函数提供已验证输出。调用结果保持来源、Owner、Capability、调用 ID、Invocation、主体、PSI、generation 及提交证明的绑定，并以不可变快照保存。Host 校验每项声明的具体 Evidence Guarantee 和适用时限。手工构造或修改的结果、跨 Run、跨 scope、错误或过期的保证统一在回调 Check 前判为 `UNKNOWN`；可求值但不满足业务断言返回 `FAIL`。
3. 两个入口互斥。需要证明“现在是什么”的 Check 用当前状态入口。调用历史入口的派生结论只覆盖已验证的调用、其结果和范围。普通 Python 可以用先前输出构造后续参数，最终证明使用 Runtime 留存的结果标识和快照。
4. SkillContract 增加 `goal_checks: tuple[Check, ...]`，列出终态必需的 `@check`，绑定时校验非空及无重复。分步 Check 使用 `goal=False`，它的失败或未知都会阻止后续调用，且其 PASS 不会充当终态记录。最终 Goal 重新按源顺序对每个所需保证和断言求值；`ctx.succeed()` 校验声明的每项 Check 都已在当前校验轮记录为 PASS。最后一次 Operation 或后续成功 Observation 会使已有 Goal 判定失效，需重新执行该 Goal 的全部 Check。成功要求最终一轮的每项 Goal Check 均通过，且无失败、拒绝、未知阶段或未决 Mutation。在同一终态校验轮中可以选取多次历史调用结果。任何一次历史调用所证明的事实范围保持不变。

### Receipt 与动作上限

- 已提交 Mutation 必须有可验证的原始 Receipt。可能发出但缺少证明、`PFCP_APPLIED_N1N2_FAILED`，或其他部分完成的结果，需要保留每个已知效果与未决状态。可证明已提交但业务断言失败时，终态保留已提交记录，业务结果为 `FAILED`。提交情况未决时为 `UNRESOLVED`。Host 继续执行原 Receipt 的 Reconcile 和显式重试授权。
- Modify 的 `ALREADY` 需要 Owner 证明当前目标已经满足、此次未发出 PFCP 或 N1/N2，以及六个目标字段相等。建议扩展 Owner 结果与 Mutation 记录，使 Host 能用原调用 Receipt 记录 `NO_EFFECT`。它可以通过业务 Goal Check，同时保留该调用未提交新效果的事实。重复键仍受 Host 防重约束；`ALREADY` 不会释放未决 Mutation 的键，也不会证明早期调用已提交。这个分支需要在 Owner 合同与 Runtime 结果模型中完成验证。
- 保留原 Contract 的 32／16／20 阈值。绑定前核实 CA-SL 的计数语义，然后决定如何把它映射到 Runtime 的计数单位。原 YAML 中的 Owner 调用数为 13／2／8，只能用于核对路径。达到上限须在下次调用尝试之前停止，已经提交或未决的效果记录继续保留，超限不会触发自动重试。

### Host 原 Run 回调

Host 对 Create N2 Setup 和 Release N1/N2 建立有界等待，绑定到原 Invocation、原 Run、当前期望步骤、业务主体及其 session generation。Release 的 N1/N2 可乱序到达，Host 按原事务分别接收、验真、缓存和去重，只有两项匹配确认后才能进入清理。命令返回和后续交付由 Host 管理。回调不会重新执行 Skill 选择或重复发起 Mutation。Modify 的 N1/N2 完成也沿原 Run 关联，但不作为原 `qos_delta_applied` Goal 的必需输入。

原型采用同进程有界等待；实际 Python 执行方式待 Runtime 实现时确定。错误主体、旧 generation、重复、超时和取消需要可测。已终态的 Run 保持终态；之后的回调和 Reconcile 只能补记 Host 事实或解析未决效果，不能恢复终态 Procedure。跨进程恢复另行设计。

## Python 调用形态

下面用提案 API 表达 Modify 的两个阶段。此片段从 `parse_n1` 返回成功的 `CallResult` 后开始；示例中的 `apply_qos_delta` 返回由 `ctx.operation()` 签发的 `CallResult`。Contract 的 `goal_checks` 声明 `n1_modify_parsed` 和 `qos_delta_applied`。分步校验成功后才提交后续调用，最终校验重用两个原始调用结果。

~~~python
parsed_evidence = (parsed, "mas::ssm.n1-modify-parsed")
parsed_input = {"result": parsed_evidence}
if ctx.postcondition(n1_modify_parsed, evidence=parsed_input, goal=False) is not Verdict.PASS:
    return ctx.stop()

# apply_qos_delta submits exactly the six values from the verified decode.
applied = apply_qos_delta(ctx, parsed.output)
if applied.outcome.status != "OK":
    return ctx.stop()

if ctx.postcondition(n1_modify_parsed, evidence=parsed_input) is not Verdict.PASS:
    return ctx.stop()

goal_input = {
    "parsed": parsed_evidence,
    "applied": (applied, "mas::upn.qos-delta-applied"),
}
if ctx.postcondition(qos_delta_applied, evidence=goal_input) is not Verdict.PASS:
    return ctx.stop()

return ctx.succeed()
~~~

Create 和 Release 各保留其命名 Node 和显式 Python 参数传递。每步用上面的分步校验；最终 Node 按下表顺序逐项校验，输入是对应调用的原始结果标识及保证名。成功只能发生在整组合格后。

## 固定源核对

三个源 Skill 固定在 ca-skills@`521bc6c`。原 [Scheme C 报告](https://github.com/odango-chan/ca-agent-demo/blob/main/artifacts/reviews/20261123-scheme-c-e2e/README.md) 提供 Development E2E 证据，生产资格仍受 Owner ToolCatalog、Receipt 和原调用 Reconcile 阻塞。

### Create

Goal 为 `pdu_session.initial_request_fulfilled`。入场 Precondition 为 `establishment.request.supported`。源 `maxActions` 为 32，有 13 次 Owner 调用。每行的 Check 在该步后执行，并在最终 Goal gate 以各自的输入再次校验。依赖列列出调用参数引用的上游输出，最后一列列出该步 Check 所需的 Evidence。

| 顺序 | YAML Node ID | Callable | 上游调用结果 | Check | Evidence |
|---|---|---|---|---|---|
| 1 | `validate-sm-subscription` | `SC.VALIDATE_SUBSCRIPTION` | — | `establishment.mas.subscription_validated` | `mas::sc.subscription-validated` |
| 2 | `skip-secondary-authentication` | `SAA.SECONDARY_AUTH` | — | `establishment.mas.secondary_auth_skipped` | `mas::saa.secondary-auth-disposition` |
| 3 | `create-sm-context` | `SC.CREATE_SM_CONTEXT` | `validate-sm-subscription.sub_summary` | `establishment.mas.context_created` | `mas::sc.context-created` |
| 4 | `register-uecm` | `SC.REGISTER_UECM` | `create-sm-context.session_keys` | `establishment.mas.uecm_registered` | `mas::sc.uecm-registered` |
| 5 | `establish-sm-policy-association` | `PA.CREATE_SM_POLICY` | `create-sm-context.session_keys` | `establishment.mas.policy_association_created` | `mas::pa.policy-association-created` |
| 6 | `select-upf-anchor` | `UPS.DECIDE_ANCHOR` | — | `establishment.mas.anchor_selected` | `mas::ups.anchor-selected` |
| 7 | `allocate-pdu-session-address` | `IAM.ALLOCATE_ADDRESS` | `select-upf-anchor.up_anchor` | `establishment.mas.address_allocated` | `mas::iam.address-allocated` |
| 8 | `modify-sm-policy-association` | `PA.UPDATE_SM_POLICY` | `create-sm-context.session_keys`, `allocate-pdu-session-address.ue_addr`, `establish-sm-policy-association.policy_assoc_id` | `establishment.mas.policy_updated` | `mas::pa.policy-updated` |
| 9 | `execute-charging-step` | `CA.CREATE_CHARGING` | — | `establishment.mas.charging_step_completed` | `mas::ca.charging-step-skipped` |
| 10 | `establish-n4-session` | `UPN.CREATE_UP_SESSION` | `modify-sm-policy-association.up_intent`, `select-upf-anchor.up_anchor`, `allocate-pdu-session-address.ue_addr` | `establishment.mas.n4_session_established` | `mas::upn.n4-session-established` |
| 11 | `signal-ue-and-access-network` | `SSM.SIGNAL_UE_AN` | `create-sm-context.session_keys`, `allocate-pdu-session-address.ue_addr`, `establish-n4-session.n4_seid` | `establishment.mas.access_network_ready` | `mas::ssm.access-network-ready` |
| 12 | `modify-n4-session` | `UPN.MODIFY_UP_SESSION` | `signal-ue-and-access-network.an_tunnel_teid`, `signal-ue-and-access-network.an_tunnel_ip`, `establish-n4-session.n4_seid` | `establishment.mas.n3_synchronized` | `mas::upn.n3-synchronized` |
| 13 | `record-session-establishment-event` | `SE.EMIT_EVENTS` | `create-sm-context.session_keys` | `establishment.mas.establishment_event_recorded` | `mas::se.establishment-event-recorded` |

[Procedure](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/establish-pdu-session-mas/assurance/procedure.yaml) · [Predicates](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/establish-pdu-session-mas/assurance/predicates.yaml) · [Contract](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/establish-pdu-session-mas/assurance/contract.yaml)

### Modify

Goal 为 `pdu_session.qos_delta_applied`。入场 Precondition 为 `modify.request.admitted`。源 `maxActions` 为 16，有 2 次 Owner 调用。每行的 Check 在该步后执行，并在最终 Goal gate 以各自的输入再次校验。依赖列列出调用参数引用的上游输出，最后一列列出该步 Check 所需的 Evidence。

| 顺序 | YAML Node ID | Callable | 上游调用结果 | Check | Evidence |
|---|---|---|---|---|---|
| 1 | `parse-n1` | `SSM.PARSE_N1_MODIFY` | — | `modify.mas.n1_parsed` | `mas::ssm.n1-modify-parsed` |
| 2 | `apply-qos-delta` | `UPN.MODIFY_QOS_DELTA` | `parse-n1.qfi`, `parse-n1.five_qi`, `parse-n1.gfbr_ul`, `parse-n1.gfbr_dl`, `parse-n1.mfbr_ul`, `parse-n1.mfbr_dl` | `modify.mas.qos_delta_applied` | `mas::upn.qos-delta-applied`、`mas::ssm.n1-modify-parsed` |

[Procedure](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/modify-pdu-session-mas/assurance/procedure.yaml) · [Predicates](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/modify-pdu-session-mas/assurance/predicates.yaml) · [Contract](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/modify-pdu-session-mas/assurance/contract.yaml)

### Release

Goal 为 `pdu_session.release_owner_transaction_completed`。入场 Precondition 为 `release.request.admitted`。源 `maxActions` 为 20，有 8 次 Owner 调用。每行的 Check 在该步后执行，并在最终 Goal gate 以各自的输入再次校验。依赖列列出调用参数引用的上游输出，最后一列列出该步 Check 所需的 Evidence。

| 顺序 | YAML Node ID | Callable | 上游调用结果 | Check | Evidence |
|---|---|---|---|---|---|
| 1 | `parse-n1` | `SSM.PARSE_N1_RELEASE` | — | `release.mas.release_parsed` | `mas::ssm.n1-release-parsed` |
| 2 | `build-command` | `SSM.BUILD_RELEASE_COMMAND` | — | `release.mas.command_built` | `mas::ssm.release-command-built` |
| 3 | `confirm-n1` | `SSM.RELEASE_CONFIRM_N1` | `build-command.release_txn`, `build-command.release_generation` | `release.mas.n1_confirmed` | `mas::ssm.release-n1-confirmed` |
| 4 | `confirm-n2` | `SSM.RELEASE_CONFIRM_N2` | `build-command.release_txn`, `build-command.release_generation` | `release.mas.release_ready` | `mas::ssm.release-n2-confirmed` |
| 5 | `delete-policy` | `PA.DELETE_SM_POLICY_C` | — | `release.mas.policy_association_released` | `mas::pa.policy-association-released` |
| 6 | `delete-user-plane` | `UPN.DELETE_UP_SESSION` | — | `release.mas.up_session_deleted` | `mas::upn.up-session-released` |
| 7 | `emit-release-event` | `SE.EMIT_RELEASE_EVENT_C` | — | `release.mas.release_event_recorded` | `mas::se.release-event-marker-written` |
| 8 | `release-sm-context` | `SC.RELEASE_SM_CONTEXT_C` | — | `release.mas.sm_context_release_progressed` | `mas::sc.context-release-committed` |

[Procedure](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/release-pdu-session-mas/assurance/procedure.yaml) · [Predicates](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/release-pdu-session-mas/assurance/predicates.yaml) · [Contract](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/release-pdu-session-mas/assurance/contract.yaml)

Modify 的 `qos_delta_applied` Check 消费 `apply-qos-delta` 和 `parse-n1` 两个调用结果，同时要求该行列出的两个 Evidence Guarantee。逐字段比较 QFI、5QI、GBR UL/DL 和 MBR UL/DL 的原始字符串；`APPLIED` 要求 `n1n2_dispatched == "1"`，`ALREADY` 要求该字段缺席。这个 Goal 只覆盖已应用并下发，或 Owner 证明已达到同一目标的事实。

Release 严格保留两项确认后的 PA → UPN → SE → SC 清理顺序。最终谓词接受 Owner 事务推进到 `RELEASING`，与独立查询得到资源已消失是不同的业务断言。

## 验证与后续实现

- 检查 Modify 片段可由 Python `ast.parse` 解析。静态核对固定源的 23 个 Owner 调用、23 项终态谓词、Guarantee，以及调用间输出依赖。每条链的逐步 Check 与最终 Gate 均可通过所提参数绑定表达。
- Runtime 实现测试覆盖缺失或错误保证、伪造结果、跨 Run/主体/会话 generation、状态 Observation 过期、分步失败后禁止调用、终态复核和受信任 SUPI。
- MAS 对接测试覆盖 APPLIED、ALREADY、部分提交及无 Receipt、原调用 Reconcile、相同动作防重、动作上限，以及 Release 的 N1/N2 乱序和重复确认。Create 应覆盖 N2 Setup 是否续接到原 Run。
- 本 ADR 当前提供静态设计核对。Python Skill 执行、CI 与三条链的 Python E2E 均待实现和验证。

## 其他设计选项

给每次 Mutation 添加独立读 Capability 可以证明当前状态，适用于明确要求独立查验目标状态的 Skill。由 Owner 提供单一的聚合证明会简化终态，但需要新的合同，还会改变这些现有 Skill 各步骤的证明来源。保留每项证据来源和最终 Check 能直接覆盖这三条 Scheme C 原始路径。
