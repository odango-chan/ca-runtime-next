import pytest

from ca_runtime import (
    CallStatus,
    Capability,
    EvidenceRef,
    HostResult,
    Invocation,
    RunStatus,
    SkillContract,
    Subject,
    Verdict,
    check,
    procedure,
    run_procedure,
)

READ = Capability("test.owner", "test.read", "READ", mutation=False)


@check
def ready(result):
    return Verdict.PASS if result.get("ready") == "1" else Verdict.FAIL


class RecordingHost:
    def __init__(self, replies=()):
        self.replies = list(replies)
        self.calls = []
        self.seen_budgets = []

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append((call_id, capability, dict(arguments)))
        self.seen_budgets.append(invocation.action_budget)
        if self.replies:
            return self.replies.pop(0)
        return HostResult(
            CallStatus.OK,
            {"ready": "1"},
            (EvidenceRef(f"evidence-{call_id}", "test.ready"),),
        )

    def verify_evidence(self, invocation, capability, call_id, evidence):
        return (
            evidence.ref == f"evidence-{call_id}"
            and evidence.guarantee == "test.ready"
        )


@procedure
def read_three(ctx):
    first = ctx.observe(READ)
    if first.status is not CallStatus.OK:
        return ctx.stop()
    second = ctx.observe(READ)
    if second.status is not CallStatus.OK:
        return ctx.stop()
    third = ctx.observe(READ)
    if third.status is not CallStatus.OK:
        return ctx.stop()
    if ctx.postcondition(ready, observation=third) is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


@procedure
def read_once(ctx):
    result = ctx.observe(READ)
    if result.status is not CallStatus.OK:
        return ctx.stop()
    if ctx.postcondition(ready, observation=result) is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


def execute(host, *, host_budget=8, skill_budget=2, entry=read_three):
    invocation = Invocation(
        "run-1",
        "test.action-budget",
        None,
        Subject("test-supi"),
        host_budget,
    )
    contract = SkillContract(
        "test.action-budget",
        None,
        (READ,),
        (ready,),
        max_actions=skill_budget,
    )
    return run_procedure(
        entry,
        host=host,
        invocation=invocation,
        contract=contract,
        installed_capabilities=(READ,),
    )


def test_skill_max_actions_is_enforced_before_the_next_dispatch():
    host = RecordingHost()
    result = execute(host, host_budget=8, skill_budget=2)

    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "ACTION_BUDGET_EXCEEDED"
    assert len(host.calls) == 2
    assert result.actions_used == 2
    assert result.action_budget == 2
    assert host.seen_budgets == [2, 2]


def test_host_budget_is_the_lower_ceiling():
    host = RecordingHost()
    result = execute(host, host_budget=1, skill_budget=16)

    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "ACTION_BUDGET_EXCEEDED"
    assert len(host.calls) == 1
    assert result.actions_used == 1
    assert result.action_budget == 1
    assert host.seen_budgets == [1]


def test_pre_dispatch_denial_does_not_consume_an_action():
    host = RecordingHost(
        [HostResult(CallStatus.DENIED, reason="AUTH_DENIED", dispatched=False)]
    )
    result = execute(host, entry=read_once)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "AUTH_DENIED"
    assert result.actions_used == 0
    assert len(host.calls) == 1


def test_dispatched_failure_consumes_an_action():
    host = RecordingHost(
        [HostResult(CallStatus.FAILED, reason="PROVIDER_FAILED", dispatched=True)]
    )
    result = execute(host, entry=read_once)

    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "PROVIDER_FAILED"
    assert result.actions_used == 1


def test_unknown_dispatch_accounting_is_counted_conservatively():
    host = RecordingHost(
        [HostResult(CallStatus.FAILED, reason="PROVIDER_FAILED")]
    )
    result = execute(host, entry=read_once)

    assert result.outcome.status is RunStatus.FAILED
    assert result.actions_used == 1


def test_invalid_host_budget_is_rejected_before_the_procedure_runs():
    host = RecordingHost()
    with pytest.raises(ValueError, match="invalid Host action budget"):
        execute(host, host_budget=0)
    assert host.calls == []


def test_invalid_skill_budget_is_rejected_before_the_procedure_runs():
    host = RecordingHost()
    with pytest.raises(ValueError, match="invalid Skill max_actions"):
        execute(host, skill_budget=0)
    assert host.calls == []


def test_invalid_dispatch_accounting_fails_closed():
    host = RecordingHost(
        [HostResult(CallStatus.OK, {"ready": "1"}, dispatched="no")]
    )
    result = execute(host, entry=read_once)

    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == "INVALID_HOST_DISPATCH_ACCOUNTING"
    assert result.actions_used == 1
