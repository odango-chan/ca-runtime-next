"""Scheme C Modify-shaped cases using a test-only Host."""

from dataclasses import dataclass, replace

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
    node,
    procedure,
    run_procedure,
)

DECODE = Capability("test-mas", "parse-n1", "SSM.PARSE_N1_MODIFY", False)
APPLY = Capability("test-mas", "apply-qos", "UPN.MODIFY_QOS_DELTA", True)
PARSED = "mas::ssm.n1-modify-parsed"
APPLIED = "mas::upn.qos-delta-applied"
FIELDS = ("qfi", "five_qi", "gfbr_ul", "gfbr_dl", "mfbr_ul", "mfbr_dl")
TARGET = dict(zip(FIELDS, ("1", "1", "100000", "100000", "200000", "200000")))


@dataclass(frozen=True)
class ModifyRequest:
    pduSessionId: int
    entryKind: str


class TestHost:
    __test__ = False

    def __init__(
        self,
        *,
        state="APPLIED",
        proof=True,
        guarantees=True,
        applied=None,
        retained_n1=True,
    ):
        self.state = state
        self.proof = proof
        self.guarantees = guarantees
        self.applied = applied
        self.calls = []
        self.evidence = {}
        self.private_n1 = {"run-1": "test-n1-artifact"} if retained_n1 else {}

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append((capability, arguments))
        if capability is DECODE:
            assert "n1_sm" not in arguments
            if invocation.id not in self.private_n1:
                return HostResult(CallStatus.FAILED, reason="N1_ARTIFACT_UNAVAILABLE")
            output = {**TARGET, "requested_kind": "qos_flow_descriptions"}
            return self._reply(
                invocation, capability, call_id, output, guarantee=PARSED
            )

        receipt = Receipt(
            "original-receipt",
            invocation.id,
            call_id,
            capability.owner_id,
            capability.capability_id,
        )
        commit = (
            CommitState.OUTCOME_UNKNOWN
            if self.state == "PFCP_APPLIED_N1N2_FAILED"
            else CommitState.COMMITTED
        )
        output = {**TARGET, "qos_delta_state": self.state}
        if self.state == "APPLIED":
            output["n1n2_dispatched"] = "1"
        if self.applied is not None:
            output.update(self.applied)
        mutation = MutationRecord(commit, receipt) if self.proof else None
        return self._reply(invocation, capability, call_id, output, APPLIED, mutation)

    def _reply(self, invocation, capability, call_id, output, guarantee, mutation=None):
        ref = EvidenceRef(f"{invocation.id}/{call_id}/{guarantee}", guarantee)
        self.evidence[ref] = (invocation, capability, call_id)
        return HostResult(CallStatus.OK, output, (ref,), mutation)

    def verify_evidence(self, invocation, capability, call_id, evidence):
        return self.guarantees and self.evidence.get(evidence) == (
            invocation,
            capability,
            call_id,
        )


@check
def admitted(supi, request):
    return (
        Verdict.PASS
        if (
            supi
            and 1 <= request.pduSessionId <= 15
            and request.entryKind
            in {"UE_INITIATED", "AMF_INITIATED", "NETWORK_TRIGGERED"}
        )
        else Verdict.FAIL
    )


@check
def n1_parsed(result):
    valid = result.get("requested_kind") == "qos_flow_descriptions" and all(
        isinstance(result.get(field), str) and result[field] for field in FIELDS
    )
    return Verdict.PASS if valid else Verdict.FAIL


@check
def qos_delta_applied(applied, parsed):
    state = applied.get("qos_delta_state")
    dispatched = (state == "APPLIED" and applied.get("n1n2_dispatched") == "1") or (
        state == "ALREADY" and "n1n2_dispatched" not in applied
    )
    return (
        Verdict.PASS
        if dispatched
        and all(
            isinstance(applied.get(field), str) and applied[field] == parsed[field]
            for field in FIELDS
        )
        else Verdict.FAIL
    )


@node
def decode(ctx):
    return ctx.observe(
        DECODE, ue_identity=ctx.subject.supi, psi=ctx.input.pduSessionId, parse_n1="1"
    )


@node
def apply_delta(ctx, parsed):
    return ctx.operation(
        APPLY,
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        qos_flows_delta="1",
        **{field: parsed.output[field] for field in FIELDS},
    )


@node
def validate_goal(ctx, parsed, applied):
    if (
        ctx.postcondition(n1_parsed, evidence={"result": (parsed, PARSED)})
        is not Verdict.PASS
    ):
        return ctx.stop()
    if (
        ctx.postcondition(
            qos_delta_applied,
            evidence={
                "applied": (applied, APPLIED),
                "parsed": (parsed, PARSED),
            },
        )
        is not Verdict.PASS
    ):
        return ctx.stop()
    return ctx.succeed()


@procedure
def modify(ctx):
    if (
        ctx.precondition(admitted, supi=ctx.subject.supi, request=ctx.input)
        is not Verdict.PASS
    ):
        return ctx.stop()
    parsed = decode(ctx)
    if parsed.status is not CallStatus.OK:
        return ctx.stop()
    if (
        ctx.postcondition(n1_parsed, evidence={"result": (parsed, PARSED)}, goal=False)
        is not Verdict.PASS
    ):
        return ctx.stop()
    applied = apply_delta(ctx, parsed)
    if applied.status is not CallStatus.OK:
        return ctx.stop()
    return validate_goal(ctx, parsed, applied)


CONTRACT = SkillContract(
    "test.modify", ModifyRequest, (DECODE, APPLY), (n1_parsed, qos_delta_applied)
)
INVOCATION = Invocation(
    "run-1", "test.modify", ModifyRequest(1, "UE_INITIATED"), Subject("test-supi"), 64
)


def run(host, entry=modify, invocation=INVOCATION, contract=CONTRACT):
    return run_procedure(
        entry,
        host=host,
        invocation=invocation,
        contract=contract,
        installed_capabilities=(DECODE, APPLY),
    )


def test_modify_matches_both_verified_results_and_retains_receipt():
    host = TestHost()
    result = run(host)
    assert result.outcome.status is RunStatus.SUCCEEDED
    assert result.outcome.mutations[0].state is CommitState.COMMITTED
    assert result.outcome.mutations[0].receipt.ref == "original-receipt"
    assert result.checks[-1].evidence == (f"run-1/2/{APPLIED}", f"run-1/1/{PARSED}")
    assert [item.status for item in result.nodes] == ["RETURNED"] * 3
    assert [item[0] for item in host.calls] == [DECODE, APPLY]
    assert host.calls[0][1] == {"ue_identity": "test-supi", "psi": 1, "parse_n1": "1"}
    assert set(vars(INVOCATION.request)) == {"pduSessionId", "entryKind"}
    assert {name: host.calls[1][1][name] for name in FIELDS} == TARGET


def test_already_reaches_goal_and_preserves_owner_commit_state():
    result = run(TestHost(state="ALREADY"))
    assert result.outcome.status is RunStatus.SUCCEEDED
    assert result.outcome.mutations[0].state is CommitState.COMMITTED
    assert result.outcome.mutations[0].receipt.ref == "original-receipt"
    assert result.checks[-1].verdict is Verdict.PASS


def test_missing_receipt_cannot_report_success():
    result = run(TestHost(proof=False))
    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.mutations[0].state is CommitState.OUTCOME_UNKNOWN


def test_exact_field_mismatch_preserves_commit_but_fails_goal():
    result = run(TestHost(applied={"gfbr_ul": "0100000"}))
    assert result.outcome.status is RunStatus.FAILED
    assert result.checks[-1].verdict is Verdict.FAIL
    assert result.outcome.mutations[0].state is CommitState.COMMITTED


def test_unverified_decode_blocks_mutation():
    host = TestHost(guarantees=False)
    result = run(host)
    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.checks[-1].reason == "EVIDENCE_UNAVAILABLE"
    assert [item[0] for item in host.calls] == [DECODE]


def test_untrusted_subject_blocks_host_calls():
    host = TestHost()
    result = run(host, invocation=replace(INVOCATION, subject=Subject("")))
    assert result.outcome.status is RunStatus.FAILED
    assert host.calls == []


def test_forged_and_foreign_call_results_are_rejected():
    originals = []

    @procedure
    def capture(ctx):
        originals.append(decode(ctx))
        return ctx.fail("TEST_CAPTURE")

    host = TestHost()
    run(host, capture)
    for result in (originals[0], CallResult(CallStatus.OK, originals[0].output)):

        @procedure
        def use(ctx):
            ctx.postcondition(n1_parsed, evidence={"result": (result, PARSED)})
            return ctx.succeed()

        report = run(host, use, invocation=replace(INVOCATION, id="run-2"))
        assert report.outcome.status is RunStatus.UNRESOLVED
        assert report.checks[-1].reason == "EVIDENCE_UNAVAILABLE"


def test_goal_cannot_omit_a_required_check():
    @procedure
    def missing_goal(ctx):
        parsed = decode(ctx)
        ctx.postcondition(n1_parsed, evidence={"result": (parsed, PARSED)})
        return ctx.succeed()

    result = run(TestHost(), missing_goal)
    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "INCOMPLETE_GOAL_CHECKS"


def test_later_observation_invalidates_goal_checks():
    @procedure
    def stale_goal(ctx):
        ctx.postcondition(n1_parsed, observation=decode(ctx))
        decode(ctx)
        return ctx.succeed()

    only_decode = replace(CONTRACT, goal_checks=(n1_parsed,))
    result = run(TestHost(), stale_goal, contract=only_decode)
    assert result.outcome.reason == "STALE_GOAL_CHECK"


def test_checks_consume_runtime_snapshot():
    @procedure
    def change_output(ctx):
        parsed = decode(ctx)
        parsed.output["requested_kind"] = "untrusted change"
        ctx.postcondition(n1_parsed, evidence={"result": (parsed, PARSED)})
        return ctx.succeed()

    result = run(
        TestHost(), change_output, contract=replace(CONTRACT, goal_checks=(n1_parsed,))
    )
    assert result.outcome.status is RunStatus.SUCCEEDED


def test_missing_private_n1_blocks_mutation():
    host = TestHost(retained_n1=False)
    result = run(host)
    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "N1_ARTIFACT_UNAVAILABLE"
    assert [item[0] for item in host.calls] == [DECODE]


def test_already_without_verified_receipt_remains_unresolved():
    result = run(TestHost(state="ALREADY", proof=False))
    assert result.outcome.status is RunStatus.UNRESOLVED
    assert result.outcome.mutations[0].state is CommitState.OUTCOME_UNKNOWN
    assert len(result.checks) == 2


def test_already_with_dispatch_field_fails_the_goal():
    result = run(TestHost(state="ALREADY", applied={"n1n2_dispatched": "0"}))
    assert result.outcome.status is RunStatus.FAILED
    assert result.checks[-1].verdict is Verdict.FAIL
    assert result.outcome.mutations[0].state is CommitState.COMMITTED


def test_pfcp_partial_completion_preserves_original_unknown_receipt():
    result = run(TestHost(state="PFCP_APPLIED_N1N2_FAILED"))
    assert result.outcome.status is RunStatus.UNRESOLVED
    mutation = result.outcome.mutations[0]
    assert mutation.state is CommitState.OUTCOME_UNKNOWN
    assert mutation.receipt.ref == "original-receipt"
    assert len(result.checks) == 2


def test_malformed_mutation_reply_keeps_submission_unresolved():
    class MalformedHost(TestHost):
        def invoke(self, invocation, capability, call_id, arguments):
            reply = super().invoke(invocation, capability, call_id, arguments)
            return None if capability is APPLY else reply

    host = MalformedHost()
    report = run(host)
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "HOST_DISPATCH_UNCERTAIN"
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )
    assert [capability for capability, _ in host.calls] == [DECODE, APPLY]


def test_malformed_receipt_keeps_submission_unresolved():
    class MalformedReceiptHost(TestHost):
        def invoke(self, invocation, capability, call_id, arguments):
            reply = super().invoke(invocation, capability, call_id, arguments)
            if capability is APPLY:
                return replace(
                    reply, mutation=MutationRecord(CommitState.COMMITTED, {})
                )
            return reply

    report = run(MalformedReceiptHost())
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "MUTATION_PROOF_UNAVAILABLE"
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_succeed_rejects_incomplete_goal_before_returning_outcome():
    @procedure
    def premature_success(ctx):
        result = ctx.succeed()
        assert result.status is RunStatus.FAILED
        assert result.reason == "INCOMPLETE_GOAL_CHECKS"
        ctx.operation(APPLY)
        return result

    host = TestHost()
    report = run(host, premature_success)
    assert report.outcome.status is RunStatus.FAILED
    assert report.outcome.reason == "INCOMPLETE_GOAL_CHECKS"
    assert host.calls == []


@pytest.mark.parametrize("second_valid", [True, False])
def test_current_state_verifies_each_ref_with_a_shared_guarantee(second_valid):
    class SharedGuaranteeHost(TestHost):
        def __init__(self):
            super().__init__()
            self.checked_refs = []

        def invoke(self, invocation, capability, call_id, arguments):
            reply = super().invoke(invocation, capability, call_id, arguments)
            first = reply.evidence[0]
            second = EvidenceRef("other-ref", first.guarantee)
            return replace(reply, evidence=(first, second))

        def verify_evidence(self, invocation, capability, call_id, evidence):
            self.checked_refs.append(evidence.ref)
            return (
                second_valid
                if evidence.ref == "other-ref"
                else super().verify_evidence(
                    invocation,
                    capability,
                    call_id,
                    evidence,
                )
            )

    @procedure
    def read_state(ctx):
        observed = decode(ctx)
        ctx.postcondition(n1_parsed, observation=observed)
        return ctx.succeed()

    host = SharedGuaranteeHost()
    report = run(host, read_state, contract=replace(CONTRACT, goal_checks=(n1_parsed,)))
    refs = (f"run-1/1/{PARSED}", "other-ref")
    assert tuple(host.checked_refs) == refs
    if second_valid:
        assert report.outcome.status is RunStatus.SUCCEEDED
        assert report.checks[-1].evidence == refs
    else:
        assert report.outcome.status is RunStatus.UNRESOLVED
        assert report.outcome.reason == "EVIDENCE_UNAVAILABLE"
        assert report.checks[-1].verdict is Verdict.UNKNOWN


class GuardHost(TestHost):
    def __init__(self, status, state, reason, **receipt_overrides):
        super().__init__()
        self.status = status
        self.reason = reason
        receipt = Receipt(
            "original-receipt", "original-run", 7, APPLY.owner_id, APPLY.capability_id
        )
        self.prior = MutationRecord(state, replace(receipt, **receipt_overrides))

    def invoke(self, invocation, capability, call_id, arguments):
        if capability is APPLY:
            self.calls.append((capability, arguments))
            return HostResult(
                self.status, reason=self.reason, prior_mutation=self.prior
            )
        return super().invoke(invocation, capability, call_id, arguments)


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
def test_guard_hit_keeps_original_receipt_without_recording_a_new_submission(
    status, state, reason, terminal
):
    host = GuardHost(status, state, reason)
    report = run(host)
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
    host = GuardHost(
        CallStatus.FAILED, CommitState.COMMITTED, "DUPLICATE_MUTATION", **overrides
    )
    report = run(host)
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
def test_retry_required_guard_hit_rejects_inconsistent_status_or_state(
    status, state, reason
):
    host = GuardHost(status, state, reason)
    report = run(host)
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "INVALID_PRIOR_MUTATION"
    assert report.outcome.prior_mutation is None
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_uncertain_call_cannot_use_original_receipt_as_current_commit_proof():
    class OldReceiptHost(GuardHost):
        def invoke(self, invocation, capability, call_id, arguments):
            result = super().invoke(invocation, capability, call_id, arguments)
            if capability is APPLY:
                return HostResult(CallStatus.OK, mutation=self.prior)
            return result

    host = OldReceiptHost(
        CallStatus.FAILED, CommitState.COMMITTED, "DUPLICATE_MUTATION"
    )
    report = run(host)
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "MUTATION_PROOF_UNAVAILABLE"
    assert report.outcome.prior_mutation is None
    assert report.outcome.mutations == (
        MutationRecord(CommitState.OUTCOME_UNKNOWN, None),
    )


def test_conflicting_guard_reply_keeps_current_proof_but_stops():
    class ConflictingHost(GuardHost):
        def invoke(self, invocation, capability, call_id, arguments):
            result = super().invoke(invocation, capability, call_id, arguments)
            if capability is APPLY:
                receipt = Receipt(
                    "current-receipt",
                    invocation.id,
                    call_id,
                    capability.owner_id,
                    capability.capability_id,
                )
                return replace(
                    result, mutation=MutationRecord(CommitState.COMMITTED, receipt)
                )
            return result

    report = run(
        ConflictingHost(CallStatus.FAILED, CommitState.COMMITTED, "DUPLICATE_MUTATION")
    )
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert report.outcome.reason == "INVALID_PRIOR_MUTATION"
    assert report.outcome.prior_mutation is None
    assert report.outcome.mutations[0].state is CommitState.COMMITTED
    assert report.outcome.mutations[0].receipt.ref == "current-receipt"
