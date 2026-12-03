# Modify Procedure Runtime 验证

本轮实现从已完成绑定的 Procedure 开始。Host 提供经过校验的 Invocation、规范 Capability 和每次调用的结果。测试中的 Host 与 Capability 是测试夹具，用真实 Runtime 执行 Modify 形态的 Procedure。

基线采用 [Scheme C final](https://github.com/odango-chan/ca-agent-demo/blob/main/artifacts/reviews/20261123-scheme-c-final/README.md) 的 [Skill 源 494b05f](https://github.com/odango-chan/ca-skills/blob/494b05f/examples/skills/modify-pdu-session-mas/assurance/procedure.yaml) 和 [Provider #27](https://github.com/odango-chan/ca-client-tools/pull/27)。该基线的公开 Modify 请求只含 `pduSessionId` 和 `entryKind`，公共 Parse 调用也不携带 N1。测试 Host 为每个 Invocation 保留对应的 N1 引用，缺失时在 Mutation 前停止。Release 的两项确认保留原 Run，Build 使用已解析的 PTI。

| 验证点 | 测试 |
|---|---|
| 可信主体及按原顺序传入六个 QoS 字段 | `test_modify_matches_both_verified_results_and_retains_receipt`、`test_untrusted_subject_blocks_host_calls` |
| 已提交、ALREADY、缺 Receipt 和部分业务失败 | `test_modify_matches_both_verified_results_and_retains_receipt`、`test_already_reaches_goal_and_preserves_owner_commit_state`、`test_already_without_verified_receipt_remains_unresolved`、`test_already_with_dispatch_field_fails_the_goal`、`test_pfcp_partial_completion_preserves_original_unknown_receipt`、`test_missing_receipt_cannot_report_success`、`test_exact_field_mismatch_preserves_commit_but_fails_goal` |
| 证据验真、隔离 Run、调用输出快照 | `test_unverified_decode_blocks_mutation`、`test_forged_and_foreign_call_results_are_rejected`、`test_checks_consume_runtime_snapshot` |
| Host 私有 N1、缺引用前置停止 | `test_modify_matches_both_verified_results_and_retains_receipt`、`test_missing_private_n1_blocks_mutation` |
| 完整 Goal 与 Observation 时效 | `test_goal_cannot_omit_a_required_check`、`test_later_observation_invalidates_goal_checks` |

在仓根使用 uv 0.13.6。开发与 CI 默认 Python 3.11。

~~~sh
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
~~~

提交前可运行 `uv run --no-sync ruff format .` 应用格式化。

## 防重结果与证据引用

Host 用 `HostResult.prior_mutation` 返回经验证的原调用记录。Runtime 在 `prior_mutation` 中保留旧 Receipt 和原提交状态，在终态 `reason` 中保留防重诊断。本次 Run 的 `mutations` 仍只记录本次可能发生的效果。旧引用仅接受已有记录的防重状态，且必须匹配 Owner 和 Capability。Host 按逻辑变更键核验它与本次请求的关系。本次实际提交仍需当前 Invocation 和调用的 Receipt。

当前状态 Postcondition 按返回的确切 EvidenceRef 逐条校验。即使两条引用使用同一个 Guarantee，过期引用也会阻断 Goal，终态为 `UNRESOLVED`。

## Modify Receipt 与业务结果

Owner 1.6.0 Receipt 的提交状态与 QoS Goal 分开记录。已验真的 `ALREADY` 保留原 `COMMITTED` Receipt。终态 Check 仍要求六个字段与已验证的目标相等，且 `n1n2_dispatched` 字段缺席。只有业务输出而缺原 Receipt 时，或 PFCP 已应用但 N1/N2 失败且提交状态未决时，Runtime 终态为 `UNRESOLVED`。

## Host 回调验证

`ca_runtime.continuation` 为一个原 Run 提供一次有界等待。Host 在命令发出前创建等待，入口按已认证的资源与事件关联取得它，并传入独立验证的回调绑定。等待核对 Invocation、Run、触发事件、期望步骤、Owner 事务引用与 generation、资源、SUPI、PSI、会话 generation 和 N1 PTI。原型只保存已验证回调的引用。Release 允许 N2 先到，等两项齐备后才唤醒原执行线程。Create 的 N2 Setup 即便先于原线程进入等待，也可被原 Run 消费。

测试通过 Runtime 的 HostPort 执行回调等待，验证顺序互换、重复与冲突、错误关联和 PTI、超时、取消及迟到回调。Host 的真实 SBI 验真、消息解码、事务注册和查找由实际接入实现。

## 后续范围

Host 尚需实现真实入口和请求校验、Owner 结果与 Receipt 验证、原调用 Reconcile、回调入口及事务注册、动作预算。真实 MAS Provider 接入、Resolver、CLI、Create/Release Python 执行及端到端验收均待完成。Receipt 缺失且 Host 无法提供合法引用时，Runtime 记录无引用的未决效果。真实 Host 应在分发前分配关联引用并持有记录，以便在原调用下完成 Reconcile。
