import pytest

from ca_runtime import Capability, CommitState, RunStatus, Verdict

from scripts.contract import CAPABILITY_BINDINGS, MAX_ACTIONS, OWNER_ID, bind_contract
from scripts.when import EVENT_TYPE, when

from support import (
    CAPABILITIES,
    CreateSmContextData,
    TestOwner,
    make_event,
    make_invocation,
    make_request,
    run_skill,
)


EXPECTED_CALLS = [
    "SC.VALIDATE_SUBSCRIPTION",
    "SAA.SECONDARY_AUTH",
    "SC.CREATE_SM_CONTEXT",
    "SC.REGISTER_UECM",
    "PA.CREATE_SM_POLICY",
    "UPS.DECIDE_ANCHOR",
    "IAM.ALLOCATE_ADDRESS",
    "PA.UPDATE_SM_POLICY",
    "CA.CREATE_CHARGING",
    "UPN.CREATE_UP_SESSION",
    "SSM.SIGNAL_UE_AN",
    "UPN.MODIFY_UP_SESSION",
    "SE.EMIT_EVENTS",
]


def test_when_selects_only_initial_create_sm_context():
    request = make_request()
    assert when(make_event(request))
    assert not when(make_event(make_request(request_type=None)))
    assert not when(make_event(make_request(request_type="EXISTING_PDU_SESSION")))
    assert not when(make_event(None))
    assert not when(make_event(request, event_type="nsmf.update-sm-context"))


def test_contract_binds_only_canonical_owner_1_6_0_capabilities():
    assert len(CAPABILITY_BINDINGS) == 13
    assert len(CAPABILITIES) == 13
    contract = bind_contract(CAPABILITIES, CreateSmContextData)
    assert contract.event_type == EVENT_TYPE
    assert contract.request_schema is CreateSmContextData
    assert len(contract.capabilities) == 13
    assert all(capability.owner_id == OWNER_ID for capability in contract.capabilities)
    assert all(capability.mutation for capability in contract.capabilities)


def test_contract_rejects_missing_or_wrong_owner_exports():
    with pytest.raises(ValueError, match="missing Capability exports"):
        bind_contract({}, CreateSmContextData)

    wrong = dict(CAPABILITIES)
    capability_id, callable_id = CAPABILITY_BINDINGS[0]
    wrong[capability_id] = Capability(
        "wrong-owner", capability_id, callable_id, True
    )
    with pytest.raises(ValueError, match="Owner 1.6.0 binding mismatch"):
        bind_contract(wrong, CreateSmContextData)


def test_success_runs_all_13_mutations_in_order_with_one_invocation():
    invocation = make_invocation()
    owner, report = run_skill(invocation=invocation)

    assert report.outcome.status is RunStatus.SUCCEEDED
    assert len(owner.calls) == 13
    assert [call["callable_id"] for call in owner.calls] == EXPECTED_CALLS
    assert [call["invocation_id"] for call in owner.calls] == [invocation.id] * 13
    assert [call["call_id"] for call in owner.calls] == list(range(1, 14))
    assert len(report.outcome.mutations) == 13
    assert all(
        mutation.state is CommitState.COMMITTED
        for mutation in report.outcome.mutations
    )
    postconditions = [
        check for check in report.checks if check.stage == "POSTCONDITION"
    ]
    assert len(postconditions) == 14
    assert all(check.verdict is Verdict.PASS for check in postconditions)
    assert report.checks[-1].evidence == (f"evidence:{invocation.id}:13",)
    assert len(report.nodes) == 14
    assert all(node.status == "RETURNED" for node in report.nodes)
    assert len(owner.calls) <= MAX_ACTIONS


def test_owner_arguments_use_host_subject_and_published_constants():
    invocation = make_invocation()
    owner, report = run_skill(invocation=invocation)
    assert report.outcome.status is RunStatus.SUCCEEDED
    request = invocation.request
    args = [call["arguments"] for call in owner.calls]

    assert args[0] == {
        "ue_identity": invocation.subject.supi,
        "psi": request.pduSessionId,
        "dnn": request.dnn,
        "sNssai": request.sNssai,
    }
    assert args[0]["ue_identity"] != request.supi
    assert args[1] == {
        "ue_identity": invocation.subject.supi,
        "required": "0",
    }
    assert args[4]["pduSessionType"] == "IPV4"
    assert args[6]["allocator"] == "LOCAL_POOL"
    assert args[7]["policyAssociationId"] == "pcf-assoc-001"
    assert args[8]["ratingGroupRefs"] == "default"
    assert args[9]["pduSessionType"] == "IPV4"
    assert args[12]["event"] == "ESTABLISHED"


def test_missing_profile_is_unknown_and_performs_no_mutation():
    invocation = make_invocation(profile=None)
    owner, report = run_skill(invocation=invocation)
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert owner.calls == []
    assert report.checks[0].verdict is Verdict.UNKNOWN


def test_non_ipv4_or_non_ssc1_profile_fails_before_mutation():
    from support import VerifiedN1Profile

    invocation = make_invocation(profile=VerifiedN1Profile("IPV6", 1))
    owner, report = run_skill(invocation=invocation)
    assert report.outcome.status is RunStatus.FAILED
    assert owner.calls == []

    invocation = make_invocation(profile=VerifiedN1Profile("IPV4", 2))
    owner, report = run_skill(invocation=invocation)
    assert report.outcome.status is RunStatus.FAILED
    assert owner.calls == []


def test_existing_request_cannot_bypass_selection_or_precondition():
    request = make_request(request_type="EXISTING_PDU_SESSION")
    assert not when(make_event(request))
    owner, report = run_skill(invocation=make_invocation(request=request))
    assert report.outcome.status is RunStatus.FAILED
    assert owner.calls == []


def test_not_committed_mutation_stops_the_procedure():
    owner, report = run_skill(owner=TestOwner(fail_at="PA.CREATE_SM_POLICY"))
    assert report.outcome.status is RunStatus.FAILED
    assert [call["callable_id"] for call in owner.calls] == EXPECTED_CALLS[:5]
    assert report.outcome.mutations[-1].state is CommitState.NOT_COMMITTED


def test_missing_receipt_is_unknown_and_never_dispatches_later_steps():
    owner, report = run_skill(
        owner=TestOwner(missing_receipt_at="UPN.CREATE_UP_SESSION")
    )
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert [call["callable_id"] for call in owner.calls] == EXPECTED_CALLS[:10]
    assert report.outcome.mutations[-1].state is CommitState.OUTCOME_UNKNOWN


def test_unverifiable_evidence_stops_before_the_next_operation():
    owner, report = run_skill(
        owner=TestOwner(invalid_evidence_at="SC.VALIDATE_SUBSCRIPTION")
    )
    assert report.outcome.status is RunStatus.UNRESOLVED
    assert [call["callable_id"] for call in owner.calls] == EXPECTED_CALLS[:1]
    assert report.outcome.mutations[0].state is CommitState.COMMITTED


def test_invalid_policy_association_output_fails_its_step_gate():
    owner, report = run_skill(
        owner=TestOwner(
            output_overrides={"PA.CREATE_SM_POLICY": {"policy_assoc_id": "bound"}}
        )
    )
    assert report.outcome.status is RunStatus.FAILED
    assert [call["callable_id"] for call in owner.calls] == EXPECTED_CALLS[:5]


def test_charging_output_is_only_a_skipped_step_marker():
    owner, report = run_skill()
    assert report.outcome.status is RunStatus.SUCCEEDED
    charging_call = next(
        call for call in owner.calls if call["callable_id"] == "CA.CREATE_CHARGING"
    )
    assert charging_call["arguments"]["ratingGroupRefs"] == "default"
    # The Owner's output contract says charging_ref="1"; it is not a
    # Charging Reservation receipt or an external charging-system proof.
    assert report.outcome.mutations[8].state is CommitState.COMMITTED
