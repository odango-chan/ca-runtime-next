"""Verify Host callback correlation through a waiting Runtime Procedure."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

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
    procedure,
    run_procedure,
)
from ca_runtime.continuation import (
    CallbackKind,
    Continuation,
    ContinuationBinding,
    DeliveryStatus,
    SessionScope,
    VerifiedCallback,
    WaitStatus,
)

CREATE_CALLBACKS = (CallbackKind.N2_SETUP_RESPONSE,)
RELEASE_CALLBACKS = (CallbackKind.N1_RELEASE_COMPLETE, CallbackKind.N2_RELEASE_RESPONSE)
BINDING = ContinuationBinding(
    "inv-42",
    "release-run",
    "trigger-42",
    "wait-for-confirmations",
    "release-transaction",
    SessionScope("sm-context", "test-supi", 1, 3),
    transaction_generation=17,
)
CREATE_BINDING = replace(
    BINDING,
    invocation_id="create-inv",
    run_id="create-run",
    trigger_event_id="create-trigger",
    step="wait-for-setup",
    transaction_ref="create-transaction",
    transaction_generation=None,
)
RECEIVE = Capability("test-owner", "wait", "receive-confirmations", False)
CLEANUP = Capability("test-owner", "finish", "finish-session-step", True)
CONFIRMED = "test-owner::confirmations"
COMPLETED = "test-owner::session-step-complete"


def callback(kind, *, binding=BINDING, pti=None):
    return VerifiedCallback(binding, kind, f"evidence/{kind.value}", pti)


def release_wait(*, timeout=5):
    return Continuation(BINDING, RELEASE_CALLBACKS, timeout=timeout, release_pti=7)


class WaitingHost:
    def __init__(self, gate):
        self.gate = gate
        self.started = Event()
        self.invocations = []
        self.completed_with = None

    def invoke(self, invocation, capability, call_id, arguments):
        self.invocations.append((invocation.id, capability, call_id))
        if capability is RECEIVE:
            self.started.set()
            result = self.gate.wait()
            if result.status is not WaitStatus.READY:
                return HostResult(
                    CallStatus.OUTCOME_UNKNOWN, reason=result.status.value
                )
            output = tuple(item.kind for item in result.callbacks)
            return HostResult(
                CallStatus.OK, output, (EvidenceRef("confirmed", CONFIRMED),)
            )

        receipt = Receipt(
            "finish-receipt",
            invocation.id,
            call_id,
            capability.owner_id,
            capability.capability_id,
        )
        mutation = MutationRecord(CommitState.COMMITTED, receipt)
        self.completed_with = arguments["confirmations"]
        return HostResult(
            CallStatus.OK,
            self.completed_with,
            (EvidenceRef("completed", COMPLETED),),
            mutation,
        )

    def verify_evidence(self, invocation, capability, call_id, evidence):
        expected = (
            ("confirmed", CONFIRMED)
            if capability is RECEIVE
            else ("completed", COMPLETED)
        )
        return (invocation.id, capability, call_id) in self.invocations and (
            evidence.ref,
            evidence.guarantee,
        ) == expected


@check
def completed(output):
    return Verdict.PASS if output else Verdict.FAIL


@procedure
def finish_after_callback(ctx):
    confirmations = ctx.observe(RECEIVE)
    if confirmations.status is not CallStatus.OK:
        return ctx.stop()
    finished = ctx.operation(CLEANUP, confirmations=confirmations.output)
    if finished.status is not CallStatus.OK:
        return ctx.stop()
    if (
        ctx.postcondition(completed, evidence={"output": (finished, COMPLETED)})
        is not Verdict.PASS
    ):
        return ctx.stop()
    return ctx.succeed()


def run(host, binding=BINDING):
    invocation = Invocation(
        binding.invocation_id, "test.callback", None, Subject(binding.session.supi), 64
    )
    contract = SkillContract(
        invocation.event_type, None, (RECEIVE, CLEANUP), (completed,)
    )
    return run_procedure(
        finish_after_callback,
        host=host,
        invocation=invocation,
        contract=contract,
        installed_capabilities=(RECEIVE, CLEANUP),
    )


def test_release_n2_before_n1_resumes_original_procedure_once():
    gate = release_wait()
    host = WaitingHost(gate)
    with ThreadPoolExecutor(max_workers=1) as workers:
        original = workers.submit(run, host)
        assert host.started.wait(2)
        n2 = callback(CallbackKind.N2_RELEASE_RESPONSE)
        n1 = callback(CallbackKind.N1_RELEASE_COMPLETE, pti=7)
        assert gate.deliver(n2) is DeliveryStatus.ACCEPTED
        assert gate.deliver(n2) is DeliveryStatus.DUPLICATE
        assert (
            gate.deliver(replace(n2, evidence_ref="different-ref"))
            is DeliveryStatus.REJECTED
        )
        assert not original.done()
        assert host.invocations == [(BINDING.invocation_id, RECEIVE, 1)]
        assert gate.deliver(n1) is DeliveryStatus.ACCEPTED
        result = original.result(timeout=2)

    assert result.outcome.status is RunStatus.SUCCEEDED
    assert result.outcome.mutations[0].receipt.invocation_id == BINDING.invocation_id
    assert host.invocations == [
        (BINDING.invocation_id, RECEIVE, 1),
        (BINDING.invocation_id, CLEANUP, 2),
    ]
    assert host.completed_with == RELEASE_CALLBACKS
    assert gate.deliver(n1) is DeliveryStatus.CLOSED
    with pytest.raises(RuntimeError, match="already been consumed"):
        gate.wait()


def test_create_setup_can_arrive_before_original_run_waits():
    gate = Continuation(CREATE_BINDING, CREATE_CALLBACKS, timeout=5)
    assert (
        gate.deliver(callback(CallbackKind.N2_SETUP_RESPONSE))
        is DeliveryStatus.REJECTED
    )
    setup = callback(CallbackKind.N2_SETUP_RESPONSE, binding=CREATE_BINDING)
    assert gate.deliver(setup) is DeliveryStatus.ACCEPTED
    host = WaitingHost(gate)
    assert run(host, CREATE_BINDING).outcome.status is RunStatus.SUCCEEDED
    assert host.invocations[-1] == (CREATE_BINDING.invocation_id, CLEANUP, 2)
    assert host.completed_with == CREATE_CALLBACKS


@pytest.mark.parametrize(
    "binding",
    [
        replace(BINDING, invocation_id="other-invocation"),
        replace(BINDING, run_id="other-run"),
        replace(BINDING, trigger_event_id="other-trigger"),
        replace(BINDING, step="other-step"),
        replace(BINDING, transaction_ref="other-transaction"),
        replace(BINDING, transaction_generation=16),
        replace(
            BINDING, session=replace(BINDING.session, resource_ref="another-context")
        ),
        replace(BINDING, session=replace(BINDING.session, supi="another-subscriber")),
        replace(BINDING, session=replace(BINDING.session, psi=2)),
        replace(BINDING, session=replace(BINDING.session, generation=2)),
    ],
)
def test_wrong_binding_does_not_poison_original_wait(binding):
    gate = release_wait()
    assert (
        gate.deliver(callback(CallbackKind.N1_RELEASE_COMPLETE, pti=7, binding=binding))
        is DeliveryStatus.REJECTED
    )
    assert (
        gate.deliver(callback(CallbackKind.N1_RELEASE_COMPLETE, pti=7))
        is DeliveryStatus.ACCEPTED
    )
    assert (
        gate.deliver(callback(CallbackKind.N2_RELEASE_RESPONSE))
        is DeliveryStatus.ACCEPTED
    )
    assert gate.wait().status is WaitStatus.READY


def test_invalid_pti_and_unexpected_kind_are_rejected():
    gate = release_wait()
    assert (
        gate.deliver(callback(CallbackKind.N1_RELEASE_COMPLETE, pti=8))
        is DeliveryStatus.REJECTED
    )
    assert (
        gate.deliver(callback(CallbackKind.N1_RELEASE_COMPLETE))
        is DeliveryStatus.REJECTED
    )
    assert (
        gate.deliver(callback(CallbackKind.N2_SETUP_RESPONSE))
        is DeliveryStatus.REJECTED
    )
    assert gate.cancel()
    assert gate.wait().status is WaitStatus.CANCELLED


def test_timeout_records_unknown_and_closes_wait_without_cleanup():
    gate = release_wait(timeout=0.01)
    host = WaitingHost(gate)
    result = run(host)
    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == WaitStatus.TIMED_OUT.value
    assert host.invocations == [(BINDING.invocation_id, RECEIVE, 1)]
    assert (
        gate.deliver(callback(CallbackKind.N2_RELEASE_RESPONSE))
        is DeliveryStatus.CLOSED
    )


def test_cancel_wakes_waiting_run_and_prevents_cleanup():
    gate = release_wait()
    host = WaitingHost(gate)
    with ThreadPoolExecutor(max_workers=1) as workers:
        original = workers.submit(run, host)
        assert host.started.wait(2)
        assert gate.cancel()
        assert original.result(timeout=2).outcome.reason == WaitStatus.CANCELLED.value
    assert host.invocations == [(BINDING.invocation_id, RECEIVE, 1)]
    assert (
        gate.deliver(callback(CallbackKind.N2_RELEASE_RESPONSE))
        is DeliveryStatus.CLOSED
    )
