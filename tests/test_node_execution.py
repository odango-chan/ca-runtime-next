"""Verify Node transfer, unified Capability calls and run-scoped outputs."""

import sys

import pytest

from ca_runtime import (
    CallStatus,
    Capability,
    CommitState,
    EvidenceRef,
    HostResult,
    Invocation,
    MutationRecord,
    Receipt,
    RunStatus,
    SkillContract,
    Subject,
    Verdict,
    check,
    node,
    run_nodes,
)
from ca_runtime.nodes import _discover_nodes

READ = Capability("test.owner", "test.read", "TEST.READ", mutation=False)
MUTATE = Capability("test.owner", "test.mutate", "TEST.MUTATE", mutation=True)
after_transfer = []
after_terminal = []


@check
def ready(output):
    return Verdict.PASS if output.get("ready") is True else Verdict.FAIL


@node(entry=True)
def start(ctx):
    if ctx.input == "mutate":
        ctx.next(mutate_node)
    if ctx.input == "return":
        ctx.next(returns_without_transfer)

    decoded = ctx.use(READ, bind="decoded")
    if decoded.call_status is CallStatus.OK:
        decoded.call_result.output["ready"] = False
    if decoded.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    if decoded.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    if decoded.call_status is not CallStatus.OK:
        ctx.next(failed)
    ctx.next(verify)
    after_transfer.append("unreachable")


@node
def verify(ctx):
    assert start.decoded.call_status is CallStatus.OK
    assert start.decoded.status == "SUCCESS"
    assert start.decoded.lifecycle == "CREATE"
    assert start.decoded.ready is True
    verdict = ctx.postcondition(ready, observation=start.decoded.call_result)
    assert verdict is Verdict.PASS
    ctx.succeed()
    after_terminal.append("unreachable")


@node
def mutate_node(ctx):
    result = ctx.use(MUTATE, bind="mutation")
    assert result.call_status is CallStatus.OK
    assert result.applied is True
    ctx.fail("MUTATION_RECORDED")
    after_terminal.append("unreachable")


@node
def unresolved(ctx):
    ctx.unknown("READ_OUTCOME_UNKNOWN")


@node
def failed(ctx):
    ctx.fail("READ_FAILED")


@node
def safe_stopped(ctx):
    ctx.stop()


@node
def returns_without_transfer(ctx):
    return None


class FakeHost:
    def __init__(self, read_reply=None):
        self.read_reply = read_reply or HostResult(
            CallStatus.OK,
            {"ready": True, "status": "SUCCESS", "lifecycle": "CREATE"},
            (EvidenceRef("read-evidence", "test.ready"),),
            dispatched=True,
        )
        self.calls = []

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append((capability, call_id, dict(arguments)))
        if capability is MUTATE:
            receipt = Receipt(
                f"receipt-{call_id}",
                invocation.id,
                call_id,
                capability.owner_id,
                capability.capability_id,
            )
            return HostResult(
                CallStatus.OK,
                {"applied": True},
                mutation=MutationRecord(CommitState.COMMITTED, receipt),
                dispatched=True,
            )
        return self.read_reply

    def verify_evidence(self, invocation, capability, call_id, evidence):
        return evidence == EvidenceRef("read-evidence", "test.ready")


def execute(host, request="read"):
    invocation = Invocation(
        "node-run",
        "test.nodes",
        request,
        Subject("test-subject"),
        8,
    )
    contract = SkillContract(
        "test.nodes",
        str,
        (READ, MUTATE),
        (ready,),
    )
    return run_nodes(
        sys.modules[__name__],
        host=host,
        invocation=invocation,
        contract=contract,
        installed_capabilities=(READ, MUTATE),
    )


def test_module_discovery_registers_every_module_node():
    entry, allowed = _discover_nodes(sys.modules[__name__])

    assert entry is start
    assert {item.name for item in allowed} == {
        "start",
        "verify",
        "mutate_node",
        "unresolved",
        "failed",
        "safe_stopped",
        "returns_without_transfer",
    }
    assert unresolved in allowed
    assert failed in allowed
    assert safe_stopped in allowed


def test_node_transfer_is_immediate_and_outputs_are_run_scoped():
    after_transfer.clear()
    after_terminal.clear()
    host = FakeHost()

    report = execute(host)

    assert report.outcome.status is RunStatus.SUCCEEDED
    assert [record.name for record in report.nodes] == ["start", "verify"]
    assert [record.status for record in report.nodes] == ["TRANSFERRED", "TERMINATED"]
    assert after_transfer == []
    assert after_terminal == []
    assert len(host.calls) == 1
    assert host.calls[0][0] is READ
    with pytest.raises(AttributeError, match="only available during a Run"):
        _ = start.decoded


def test_unknown_read_transfers_to_unresolved_without_running_success_node():
    host = FakeHost(
        HostResult(
            CallStatus.OUTCOME_UNKNOWN,
            reason="READ_TIMEOUT",
            dispatched=True,
        )
    )

    report = execute(host)

    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "READ_TIMEOUT"
    assert report.nodes[0].status == "TRANSFERRED"
    assert [record.name for record in report.nodes] == ["start", "unresolved"]
    assert len(host.calls) == 1


def test_denied_read_transfers_to_safe_stop_and_refunds_pre_dispatch_action():
    host = FakeHost(
        HostResult(
            CallStatus.DENIED,
            reason="AUTH_DENIED",
            dispatched=False,
        )
    )

    report = execute(host)

    assert report.outcome.status is RunStatus.SAFE_STOPPED
    assert report.outcome.reason == "AUTH_DENIED"
    assert report.nodes[0].status == "TRANSFERRED"
    assert [record.name for record in report.nodes] == ["start", "safe_stopped"]
    assert report.actions_used == 0


def test_failed_read_transfers_to_failed_terminal():
    host = FakeHost(
        HostResult(
            CallStatus.FAILED,
            reason="PROVIDER_FAILED",
            dispatched=True,
        )
    )

    report = execute(host)

    assert report.outcome.status is RunStatus.FAILED
    assert report.outcome.reason == "PROVIDER_FAILED"
    assert report.nodes[0].status == "TRANSFERRED"
    assert [record.name for record in report.nodes] == ["start", "failed"]
    assert report.actions_used == 1


def test_ctx_use_routes_mutation_and_preserves_receipt():
    report = execute(FakeHost(), request="mutate")

    assert report.outcome.status is RunStatus.FAILED
    assert report.outcome.reason == "MUTATION_RECORDED"
    assert len(report.outcome.mutations) == 1
    mutation = report.outcome.mutations[0]
    assert mutation.state is CommitState.COMMITTED
    assert mutation.receipt.ref == "receipt-1"
    assert len(report.nodes) == 2
    assert report.nodes[-1].name == "mutate_node"


def test_node_that_returns_without_transfer_fails_closed():
    report = execute(FakeHost(), request="return")

    assert report.outcome.status is RunStatus.FAILED
    assert report.outcome.reason == "NODE_RETURNED_WITHOUT_TRANSFER"
    assert [record.name for record in report.nodes] == [
        "start",
        "returns_without_transfer",
    ]
