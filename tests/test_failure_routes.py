"""Verify Python authoring can retain CA-SL per-stage terminal routes."""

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

READ = Capability("test.owner", "test.read", "READ", mutation=False)
MUTATE = Capability("test.owner", "test.mutate", "MUTATE", mutation=True)


class RouteHost:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append((capability, call_id, dict(arguments)))
        return self.reply

    def verify_evidence(self, invocation, capability, call_id, evidence):
        return evidence == EvidenceRef("read-evidence", "test.ready")


@check
def ready(output):
    return Verdict.PASS if output.get("ready") == "1" else Verdict.FAIL


@check
def rejected():
    return Verdict.FAIL


@check
def unknown():
    return Verdict.UNKNOWN


@procedure
def read_with_failure_route(ctx):
    result = ctx.observe(
        READ,
        failure_routes={"FAILED": RunStatus.SAFE_STOPPED},
    )
    if result.status is not CallStatus.OK:
        return ctx.stop()
    return ctx.succeed()


@procedure
def mutate_with_unknown_safe_route(ctx):
    result = ctx.operation(
        MUTATE,
        failure_routes={"OUTCOME_UNKNOWN": RunStatus.SAFE_STOPPED},
    )
    if result.status is not CallStatus.OK:
        return ctx.stop()
    return ctx.succeed()


@procedure
def mutate_with_not_committed_route(ctx):
    result = ctx.operation(
        MUTATE,
        failure_routes={"NOT_COMMITTED": RunStatus.SAFE_STOPPED},
    )
    if result.status is not CallStatus.OK:
        return ctx.stop()
    return ctx.succeed()


@procedure
def precondition_with_route(ctx):
    verdict = ctx.precondition(rejected, on_fail=RunStatus.SAFE_STOPPED)
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


@procedure
def precondition_unknown_with_route(ctx):
    verdict = ctx.precondition(unknown, on_unknown=RunStatus.SAFE_STOPPED)
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


@procedure
def postcondition_with_route(ctx):
    result = ctx.observe(READ)
    if result.status is not CallStatus.OK:
        return ctx.stop()
    verdict = ctx.postcondition(
        ready,
        observation=result,
        goal=False,
        on_fail=RunStatus.SAFE_STOPPED,
    )
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


@procedure
def postcondition_unknown_with_route(ctx):
    result = ctx.observe(READ)
    if result.status is not CallStatus.OK:
        return ctx.stop()
    verdict = ctx.postcondition(
        ready,
        evidence={"result": (result, "test.ready")},
        goal=False,
        on_unknown=RunStatus.SAFE_STOPPED,
    )
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


@procedure
def goal_postcondition_with_failure_route(ctx):
    result = ctx.observe(READ)
    if result.status is not CallStatus.OK:
        return ctx.stop()
    verdict = ctx.postcondition(
        ready,
        observation=result,
        goal=True,
        on_fail=RunStatus.SAFE_STOPPED,
        on_unknown=RunStatus.UNRESOLVED,
    )
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


def test_goal_postcondition_failure_route_is_preserved():
    host = RouteHost(
        HostResult(
            CallStatus.OK,
            {"ready": "0"},
            (EvidenceRef("read-evidence", "test.ready"),),
            dispatched=True,
        )
    )
    result = execute(host, goal_postcondition_with_failure_route)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "CHECK_FAILED"


def test_goal_postcondition_unknown_route_is_preserved():
    host = RouteHost(HostResult(CallStatus.OK, {"ready": "1"}, dispatched=True))
    result = execute(host, goal_postcondition_with_failure_route)

    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == "EVIDENCE_UNAVAILABLE"


@procedure
def successful_read_claimed_as_not_dispatched(ctx):
    result = ctx.observe(READ)
    if result.status is not CallStatus.OK:
        return ctx.stop()
    return ctx.succeed()


@procedure
def invalid_failure_route(ctx):
    result = ctx.observe(
        READ,
        failure_routes={"FAILED": "SAFE_STOPPED"},
    )
    if result.status is not CallStatus.OK:
        return ctx.stop()
    return ctx.succeed()


def execute(host, entry, *, capabilities=(READ,), goal_checks=(ready,)):
    invocation = Invocation(
        "route-invocation",
        "test.routes",
        None,
        Subject("test-subject"),
        8,
    )
    contract = SkillContract(
        invocation.event_type,
        None,
        capabilities,
        goal_checks,
    )
    return run_procedure(
        entry,
        host=host,
        invocation=invocation,
        contract=contract,
        installed_capabilities=capabilities,
    )


def test_operation_failure_route_maps_failed_to_safe_stopped():
    host = RouteHost(
        HostResult(CallStatus.FAILED, reason="PROVIDER_FAILED", dispatched=True)
    )
    result = execute(host, read_with_failure_route)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "PROVIDER_FAILED"


def test_not_committed_route_uses_owner_commit_proof_state():
    receipt = Receipt(
        "not-committed", "route-invocation", 1, "test.owner", "test.mutate"
    )
    host = RouteHost(
        HostResult(
            CallStatus.FAILED,
            mutation=MutationRecord(CommitState.NOT_COMMITTED, receipt),
            reason="OWNER_REJECTED",
            dispatched=True,
        )
    )
    result = execute(host, mutate_with_not_committed_route, capabilities=(MUTATE,))

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "OWNER_REJECTED"
    assert result.outcome.mutations[0].state is CommitState.NOT_COMMITTED


def test_dispatched_mutation_failure_without_commit_proof_is_unresolved():
    host = RouteHost(
        HostResult(
            CallStatus.FAILED,
            reason="PROVIDER_FAILED",
            dispatched=True,
        )
    )
    result = execute(host, mutate_with_not_committed_route, capabilities=(MUTATE,))

    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == "PROVIDER_FAILED"
    assert result.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )
    assert result.actions_used == 1


def test_missing_mutation_proof_cannot_be_softened_by_unknown_route():
    host = RouteHost(
        HostResult(
            CallStatus.FAILED,
            reason="PROVIDER_FAILED",
            dispatched=True,
        )
    )
    result = execute(host, mutate_with_unknown_safe_route, capabilities=(MUTATE,))

    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == "PROVIDER_FAILED"
    assert result.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_pre_dispatch_mutation_failure_without_proof_is_known_failed():
    host = RouteHost(
        HostResult(
            CallStatus.FAILED,
            reason="VALIDATION_FAILED",
            dispatched=False,
        )
    )
    result = execute(host, mutate_with_not_committed_route, capabilities=(MUTATE,))

    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "VALIDATION_FAILED"
    assert result.outcome.mutations == ()
    assert result.actions_used == 0


def test_denied_mutation_cannot_claim_external_dispatch():
    host = RouteHost(
        HostResult(
            CallStatus.DENIED,
            reason="AUTH_DENIED",
            dispatched=True,
        )
    )
    result = execute(host, mutate_with_not_committed_route, capabilities=(MUTATE,))

    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == "INVALID_HOST_DISPATCH_ACCOUNTING"
    assert result.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_prior_not_committed_receipt_uses_not_committed_route():
    prior = MutationRecord(
        CommitState.NOT_COMMITTED,
        Receipt(
            "prior-not-committed",
            "previous-invocation",
            1,
            "test.owner",
            "test.mutate",
        ),
    )
    host = RouteHost(
        HostResult(
            CallStatus.FAILED,
            reason="RETRY_REQUIRED",
            prior_mutation=prior,
            dispatched=False,
        )
    )
    result = execute(host, mutate_with_not_committed_route, capabilities=(MUTATE,))

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "RETRY_REQUIRED"
    assert result.actions_used == 0


def test_uncertain_prior_mutation_dedupe_is_pre_dispatch_and_refunds_budget():
    for reason in ("MUTATION_PENDING", "MUTATION_OUTCOME_UNKNOWN"):
        prior = MutationRecord(
            CommitState.OUTCOME_UNKNOWN,
            Receipt(
                f"prior-{reason.lower()}",
                "previous-invocation",
                1,
                "test.owner",
                "test.mutate",
            ),
        )
        host = RouteHost(
            HostResult(
                CallStatus.OUTCOME_UNKNOWN,
                reason=reason,
                prior_mutation=prior,
                dispatched=False,
            )
        )
        result = execute(
            host,
            mutate_with_not_committed_route,
            capabilities=(MUTATE,),
        )

        assert result.outcome.status is RunStatus.UNRESOLVED
        assert result.outcome.reason == reason
        assert result.outcome.mutations == ()
        assert result.outcome.prior_mutation == prior
        assert result.actions_used == 0
        assert len(host.calls) == 1


def test_precondition_failure_route_is_preserved():
    host = RouteHost(HostResult(CallStatus.FAILED))
    result = execute(host, precondition_with_route)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert host.calls == []


def test_precondition_unknown_route_is_preserved():
    host = RouteHost(HostResult(CallStatus.FAILED))
    result = execute(host, precondition_unknown_with_route)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert host.calls == []


def test_postcondition_failure_route_is_preserved():
    host = RouteHost(
        HostResult(
            CallStatus.OK,
            {"ready": "0"},
            (EvidenceRef("read-evidence", "test.ready"),),
            dispatched=True,
        )
    )
    result = execute(host, postcondition_with_route)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "CHECK_FAILED"


def test_postcondition_unknown_route_is_preserved():
    host = RouteHost(HostResult(CallStatus.OK, {"ready": "1"}, dispatched=True))
    result = execute(host, postcondition_unknown_with_route)

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "EVIDENCE_UNAVAILABLE"


def test_successful_read_cannot_claim_it_was_not_dispatched():
    host = RouteHost(
        HostResult(
            CallStatus.OK,
            {"ready": "1"},
            (EvidenceRef("read-evidence", "test.ready"),),
            dispatched=False,
        )
    )
    result = execute(host, successful_read_claimed_as_not_dispatched)

    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.reason == "INVALID_HOST_DISPATCH_ACCOUNTING"
    assert result.actions_used == 1


def test_invalid_failure_route_is_rejected_before_host_dispatch():
    host = RouteHost(HostResult(CallStatus.OK, {"ready": "1"}, dispatched=True))
    result = execute(host, invalid_failure_route)

    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "INVALID_CALL_FAILURE_ROUTES"
    assert host.calls == []
