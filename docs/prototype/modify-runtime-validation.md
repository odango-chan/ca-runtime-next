# Modify Procedure Runtime 验证

本轮实现从已完成绑定的 Procedure 开始。Host 提供经过校验的 Invocation、规范 Capability 和每次调用的结果。测试中的 Host 与 Capability 是测试夹具，用真实 Runtime 执行 Modify 形态的 Procedure。

| 验证点 | 测试 |
|---|---|
| 可信主体及按原顺序传入六个 QoS 字段 | `test_modify_matches_both_verified_results_and_retains_receipt`、`test_untrusted_subject_blocks_host_calls` |
| 已提交、无新效果、缺 Receipt 和部分业务失败 | `test_modify_matches_both_verified_results_and_retains_receipt`、`test_already_retains_verified_no_effect`、`test_missing_receipt_cannot_report_success`、`test_exact_field_mismatch_preserves_commit_but_fails_goal` |
| 证据验真、隔离 Run、调用输出快照 | `test_unverified_decode_blocks_mutation`、`test_forged_and_foreign_call_results_are_rejected`、`test_checks_consume_runtime_snapshot` |
| 完整 Goal 与 Observation 时效 | `test_goal_cannot_omit_a_required_check`、`test_later_observation_invalidates_goal_checks` |

运行方式

~~~sh
python -m pip install ".[test]"
python -m pytest
~~~

## 后续范围

Host 尚需实现真实入口和请求校验、Owner 结果与 Receipt 验证、原调用 Reconcile、同 Run 回调和动作预算。真实 MAS Provider 接入、Resolver、CLI、Create/Release Python 执行及端到端验收均待完成。Receipt 缺失且 Host 无法提供合法引用时，Runtime 记录无引用的未决效果。真实 Host 应在分发前分配关联引用并持有记录，以便在原调用下完成 Reconcile。
