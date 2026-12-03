from dataclasses import replace

import pytest

from ca_runtime import (
    CallResult,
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

READ = Capability("test-owner", "test.read", "TEST.READ", False)
MUTATE = Capability("test-owner", "test.mutate", "TEST.MUTATE", True)
READ_GUARANTEE = "test.resource-ready"
MUTATE_GUARANTEE = "test.resource-applied"


@check
def ready(result):
    return Verdict.PASS if result.get("ready") is True else Verdict.FAIL


@check
def applied(result):
    return Verdict.PASS if result.get("applied") is True else Verdict.FAIL


class FakeHost:
    def __init__(self, *, evidence_valid=True, extra_evidence=False):
        self.evidence_valid = evidence_valid
        self.extra_evidence = extra_evidence
        self.evidence = {}
        self.calls = []

    def _reply(self, invocation, capability, call_id, output, guarantee, mutation=None):
        refs = [EvidenceRef(f"{invocation.id}/{call_id}/{guarantee}", guarantee)]
        if self.extra_evidence:
            refs.append(EvidenceRef("shared-evidence-ref", guarantee))
        for ref in refs:
            self.evidence[ref] = (invocation, capability, call_id)
        return HostResult(
            CallStatus.OK,
            output,
            tuple(refs),
            mutation,
            dispatched=True,
        )

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append((capability, call_id, dict(arguments)))
        if capability is READ:
            return self._reply(
                invocation,
                capability,
                call_id,
                {"ready": True},
                READ_GUARANTEE,
            )
        receipt = Receipt(
            f"receipt-{invocation.id}-{call_id}",
            invocation.id,
            call_id,
            capability.owner_id,
            capability.capability_id,
        )
        return self._reply(
            invocation,
            capability,
            call_id,
            {"applied": True},
            MUTATE_GUARANTEE,
            MutationRecord(CommitState.COMMITTED, receipt),
        )

    def verify_evidence(self, invocation, capability, call_id, evidence):
        return self.evidence_valid and self.evidence.get(evidence) == (
            invocation,
            capability,
            call_id,
        )


def invocation(run_id="run-1"):
    return Invocation(
        run_id,
        "test.runtime",
        None,
        Subject("test-subject"),
        8,
    )


def execute(
    host,
    entry,
    *,
    current_invocation=None,
    goal_checks=(ready,),
    capabilities=(READ, MUTATE),
):
    current_invocation = current_invocation or invocation()
    contract = SkillContract(
        current_invocation.event_type,
        None,
        capabilities,
        goal_checks,
    )
    return run_procedure(
        entry,
        host=host,
        invocation=current_invocation,
        contract=contract,
        installed_capabilities=capabilities,
    )


def test_forged_and_foreign_call_results_are_rejected():
    captured = []

    @procedure
    def capture(ctx):
        captured.append(ctx.observe(READ))
        return ctx.fail("CAPTURE_COMPLETE")

    host = FakeHost()
    execute(host, capture)

    for result in (captured[0], CallResult(CallStatus.OK, captured[0].output)):

        @procedure
        def use_foreign_result(ctx):
            ctx.postcondition(
                ready,
                evidence={"result": (result, READ_GUARANTEE)},
            )
            return ctx.succeed()

        report = execute(
            host,
            use_foreign_result,
            current_invocation=invocation("run-2"),
        )
        assert report.outcome.status is RunStatus.UNRESOLVED
        assert report.checks[-1].reason == "EVIDENCE_UNAVAILABLE"


def test_goal_cannot_omit_a_required_check():
    @procedure
    def missing_goal(ctx):
        observed = ctx.observe(READ)
        ctx.postcondition(
            ready,
            evidence={"result": (observed, READ_GUARANTEE)},
        )
        return ctx.succeed()

    report = execute(
        FakeHost(),
        missing_goal,
        goal_checks=(ready, applied),
    )
    assert report.outcome.status is RunStatus.FAILED
    assert report.outcome.reason == "INCOMPLETE_GOAL_CHECKS"


def test_later_observation_invalidates_goal_checks():
    @procedure
    def stale_goal(ctx):
        first = ctx.observe(READ)
        ctx.postcondition(ready, observation=first)
        ctx.observe(READ)
        return ctx.succeed()

    report = execute(FakeHost(), stale_goal)
    assert report.outcome.status is RunStatus.FAILED
    assert report.outcome.reason == "STALE_GOAL_CHECK"


def test_checks_consume_the_runtime_snapshot_not_mutated_output():
    @procedure
    def mutate_returned_output(ctx):
        observed = ctx.observe(READ)
        observed.output["ready"] = False
        ctx.postcondition(
            ready,
            evidence={"result": (observed, READ_GUARANTEE)},
        )
        return ctx.succeed()

    report = execute(FakeHost(), mutate_returned_output)
    assert report.outcome.status is RunStatus.SUCCEEDED
    assert report.checks[-1].verdict is Verdict.PASS


def test_missing_or_unverified_evidence_is_unknown():
    @procedure
    def check_unverified(ctx):
        observed = ctx.observe(READ)
        ctx.postcondition(
            ready,
            evidence={"result": (observed, READ_GUARANTEE)},
        )
        return ctx.succeed()

    report = execute(FakeHost(evidence_valid=False), check_unverified)
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "EVIDENCE_UNAVAILABLE"
    assert report.checks[-1].verdict is Verdict.UNKNOWN


def test_each_evidence_reference_is_verified_for_a_shared_guarantee():
    @procedure
    def check_observation(ctx):
        observed = ctx.observe(READ)
        ctx.postcondition(ready, observation=observed)
        return ctx.succeed()

    host = FakeHost(extra_evidence=True)
    report = execute(host, check_observation)
    refs = (f"run-1/1/{READ_GUARANTEE}", "shared-evidence-ref")
    assert report.outcome.status is RunStatus.SUCCEEDED
    assert report.checks[-1].evidence == refs


def test_committed_mutation_retains_its_receipt_and_can_satisfy_goal():
    @procedure
    def apply_and_verify(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        if (
            ctx.postcondition(
                applied,
                evidence={"result": (result, MUTATE_GUARANTEE)},
            )
            is not Verdict.PASS
        ):
            return ctx.stop()
        return ctx.succeed()

    report = execute(FakeHost(), apply_and_verify, goal_checks=(applied,))
    assert report.outcome.status is RunStatus.SUCCEEDED
    assert report.outcome.mutations[0].state is CommitState.COMMITTED
    assert report.outcome.mutations[0].receipt.ref == "receipt-run-1-1"


def test_malformed_mutation_reply_keeps_submission_unresolved():
    class MalformedHost(FakeHost):
        def invoke(self, current_invocation, capability, call_id, arguments):
            if capability is MUTATE:
                self.calls.append((capability, call_id, dict(arguments)))
                return None
            return super().invoke(current_invocation, capability, call_id, arguments)

    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    report = execute(MalformedHost(), mutate, goal_checks=(applied,))
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "HOST_DISPATCH_UNCERTAIN"
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_malformed_receipt_keeps_submission_unresolved():
    class MalformedReceiptHost(FakeHost):
        def invoke(self, current_invocation, capability, call_id, arguments):
            if capability is MUTATE:
                self.calls.append((capability, call_id, dict(arguments)))
                evidence = EvidenceRef(
                    f"{current_invocation.id}/{call_id}/{MUTATE_GUARANTEE}",
                    MUTATE_GUARANTEE,
                )
                self.evidence[evidence] = (
                    current_invocation,
                    capability,
                    call_id,
                )
                return HostResult(
                    CallStatus.OK,
                    {"applied": True},
                    (evidence,),
                    MutationRecord(CommitState.COMMITTED, {}),
                    dispatched=True,
                )
            return super().invoke(current_invocation, capability, call_id, arguments)

    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    report = execute(MalformedReceiptHost(), mutate, goal_checks=(applied,))
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "MUTATION_PROOF_UNAVAILABLE"
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


class GuardHost(FakeHost):
    def __init__(self, status, state, reason, **receipt_overrides):
        super().__init__()
        self.status = status
        self.reason = reason
        receipt = Receipt(
            "original-receipt",
            "original-run",
            7,
            MUTATE.owner_id,
            MUTATE.capability_id,
        )
        self.prior = MutationRecord(state, replace(receipt, **receipt_overrides))

    def invoke(self, current_invocation, capability, call_id, arguments):
        if capability is MUTATE:
            self.calls.append((capability, call_id, dict(arguments)))
            return HostResult(
                self.status,
                reason=self.reason,
                prior_mutation=self.prior,
                dispatched=False,
            )
        return super().invoke(current_invocation, capability, call_id, arguments)


@pytest.mark.parametrize(
    "status,state,reason,terminal",
    [
        (
            CallStatus.FAILED,
            CommitState.COMMITTED,
            "DUPLICATE_MUTATION",
            RunStatus.FAILED,
        ),
        (
            CallStatus.FAILED,
            CommitState.NOT_COMMITTED,
            "RETRY_REQUIRED",
            RunStatus.FAILED,
        ),
        (
            CallStatus.OUTCOME_UNKNOWN,
            CommitState.OUTCOME_UNKNOWN,
            "MUTATION_PENDING",
            RunStatus.UNRESOLVED,
        ),
        (
            CallStatus.OUTCOME_UNKNOWN,
            CommitState.OUTCOME_UNKNOWN,
            "MUTATION_OUTCOME_UNKNOWN",
            RunStatus.UNRESOLVED,
        ),
    ],
)
def test_guard_hit_preserves_original_receipt_without_new_submission(
    status, state, reason, terminal
):
    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    host = GuardHost(status, state, reason)
    report = execute(host, mutate, goal_checks=(applied,))
    assert report.outcome.status is terminal
    assert report.outcome.reason == reason
    assert report.outcome.mutations == ()
    assert report.outcome.prior_mutation == host.prior


@pytest.mark.parametrize(
    "overrides",
    [
        {"owner_id": "wrong-owner"},
        {"capability_id": "wrong-capability"},
        {"invocation_id": "run-1", "call_id": 2},
    ],
)
def test_guard_hit_rejects_unbound_original_receipt(overrides):
    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    host = GuardHost(
        CallStatus.FAILED,
        CommitState.COMMITTED,
        "DUPLICATE_MUTATION",
        **overrides,
    )
    report = execute(host, mutate, goal_checks=(applied,))
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "INVALID_PRIOR_MUTATION"
    assert report.outcome.prior_mutation is None


@pytest.mark.parametrize(
    "status,state,reason",
    [
        (CallStatus.OUTCOME_UNKNOWN, CommitState.NOT_COMMITTED, "RETRY_REQUIRED"),
        (CallStatus.FAILED, CommitState.COMMITTED, "RETRY_REQUIRED"),
        (CallStatus.FAILED, CommitState.NOT_COMMITTED, "DUPLICATE_MUTATION"),
    ],
)
def test_retry_guard_rejects_inconsistent_status_or_state(status, state, reason):
    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    report = execute(
        GuardHost(status, state, reason),
        mutate,
        goal_checks=(applied,),
    )
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "INVALID_PRIOR_MUTATION"
    assert report.outcome.prior_mutation is None
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_original_receipt_cannot_prove_a_current_mutation():
    class OldReceiptHost(GuardHost):
        def invoke(self, current_invocation, capability, call_id, arguments):
            result = super().invoke(
                current_invocation, capability, call_id, arguments
            )
            if capability is MUTATE:
                return HostResult(
                    CallStatus.OK,
                    {"applied": True},
                    mutation=self.prior,
                    dispatched=True,
                )
            return result

    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    host = OldReceiptHost(
        CallStatus.FAILED,
        CommitState.COMMITTED,
        "DUPLICATE_MUTATION",
    )
    report = execute(host, mutate, goal_checks=(applied,))
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "MUTATION_PROOF_UNAVAILABLE"
    assert report.outcome.prior_mutation is None
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_conflicting_guard_reply_keeps_current_proof_but_stops():
    class ConflictingHost(GuardHost):
        def invoke(self, current_invocation, capability, call_id, arguments):
            result = super().invoke(
                current_invocation, capability, call_id, arguments
            )
            if capability is MUTATE:
                receipt = Receipt(
                    "current-receipt",
                    current_invocation.id,
                    call_id,
                    capability.owner_id,
                    capability.capability_id,
                )
                return replace(
                    result,
                    mutation=MutationRecord(CommitState.COMMITTED, receipt),
                )
            return result

    @procedure
    def mutate(ctx):
        result = ctx.operation(MUTATE)
        if result.status is not CallStatus.OK:
            return ctx.stop()
        return ctx.succeed()

    report = execute(
        ConflictingHost(
            CallStatus.FAILED,
            CommitState.COMMITTED,
            "DUPLICATE_MUTATION",
        ),
        mutate,
        goal_checks=(applied,),
    )
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "INVALID_PRIOR_MUTATION"
    assert report.outcome.prior_mutation is None
    assert report.outcome.mutations[0].state is CommitState.COMMITTED
    assert report.outcome.mutations[0].receipt.ref == "current-receipt"
