"""Exercise the real Create/Modify Python Skill ports against a fake Owner Host."""

import sys
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Event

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
    Subject,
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

ROOT = Path(__file__).resolve().parents[1]


def load_skill_module(name, relative_path):
    spec = spec_from_file_location(name, ROOT / relative_path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CREATE_CONTRACT = load_skill_module(
    "mas_create_contract",
    "examples/skills/establish-pdu-session-mas/scripts/contract.py",
)
CREATE_PROCEDURE = load_skill_module(
    "mas_create_procedure",
    "examples/skills/establish-pdu-session-mas/scripts/procedure.py",
)
MODIFY_CONTRACT = load_skill_module(
    "mas_modify_contract",
    "examples/skills/modify-pdu-session-mas/scripts/contract.py",
)
MODIFY_PROCEDURE = load_skill_module(
    "mas_modify_procedure",
    "examples/skills/modify-pdu-session-mas/scripts/procedure.py",
)

SUPI = "imsi-001010000000001"
QOS_TARGET = {
    "qfi": "1",
    "five_qi": "1",
    "gfbr_ul": "100000",
    "gfbr_dl": "100000",
    "mfbr_ul": "200000",
    "mfbr_dl": "200000",
}

CREATE_OUTPUTS = {
    "SC.VALIDATE_SUBSCRIPTION": {"sub_summary": "ok"},
    "SAA.SECONDARY_AUTH": {"phase": "SKIPPED"},
    "SC.CREATE_SM_CONTEXT": {
        "lifecycle": "OPERATIONAL",
        "session_keys": "session-keys-1",
    },
    "SC.REGISTER_UECM": {"uecm_registered": "1"},
    "PA.CREATE_SM_POLICY": {"policy_assoc_id": "pcf-association-1"},
    "UPS.DECIDE_ANCHOR": {"up_anchor": "1"},
    "IAM.ALLOCATE_ADDRESS": {"ue_addr": "1"},
    "PA.UPDATE_SM_POLICY": {
        "policy_assoc_id": "pcf-association-1",
        "up_intent": "up-intent-1",
    },
    "CA.CREATE_CHARGING": {"charging_ref": "1"},
    "UPN.CREATE_UP_SESSION": {"est_done": "1", "n4_seid": "n4-seid-1"},
    "SSM.SIGNAL_UE_AN": {
        "an_tunnel": "1",
        "an_tunnel_teid": "ran-teid-1",
        "an_tunnel_ip": "192.0.2.10",
    },
    "UPN.MODIFY_UP_SESSION": {"n3_synced": "1"},
    "SE.EMIT_EVENTS": {"last_event": "1"},
}

CREATE_GUARANTEES = {
    "SC.VALIDATE_SUBSCRIPTION": "sc.subscription-validated",
    "SAA.SECONDARY_AUTH": "saa.secondary-auth-disposition",
    "SC.CREATE_SM_CONTEXT": "sc.context-created",
    "SC.REGISTER_UECM": "sc.uecm-registered",
    "PA.CREATE_SM_POLICY": "pa.policy-association-created",
    "UPS.DECIDE_ANCHOR": "ups.anchor-selected",
    "IAM.ALLOCATE_ADDRESS": "iam.address-allocated",
    "PA.UPDATE_SM_POLICY": "pa.policy-updated",
    "CA.CREATE_CHARGING": "ca.charging-step-skipped",
    "UPN.CREATE_UP_SESSION": "upn.n4-session-established",
    "SSM.SIGNAL_UE_AN": "ssm.access-network-ready",
    "UPN.MODIFY_UP_SESSION": "upn.n3-synchronized",
    "SE.EMIT_EVENTS": "se.establishment-event-recorded",
}


class MASHost:
    def __init__(self, outputs, guarantees, *, continuation=None):
        self.outputs = outputs
        self.guarantees = guarantees
        self.continuation = continuation
        self.continuation_status = None
        self.signal_started = Event()
        self.calls = []
        self.evidence = {}
        self.callback_evidence = []

    def invoke(self, invocation, capability, call_id, arguments):
        callable_id = capability.callable_id
        self.calls.append(
            (invocation.id, call_id, callable_id, dict(arguments), capability)
        )

        if callable_id == "SSM.SIGNAL_UE_AN" and self.continuation is not None:
            self.signal_started.set()
            result = self.continuation.wait()
            self.continuation_status = result.status
            if result.status is not WaitStatus.READY:
                receipt = Receipt(
                    f"receipt:{invocation.id}:{call_id}",
                    invocation.id,
                    call_id,
                    capability.owner_id,
                    capability.capability_id,
                )
                return HostResult(
                    CallStatus.OUTCOME_UNKNOWN,
                    reason=result.status.value,
                    mutation=MutationRecord(CommitState.OUTCOME_UNKNOWN, receipt),
                    dispatched=True,
                )
            self.callback_evidence.extend(
                callback.evidence_ref for callback in result.callbacks
            )

        output = dict(self.outputs[callable_id])
        guarantee = self.guarantees[callable_id]
        evidence = EvidenceRef(f"{invocation.id}:{call_id}", guarantee)
        self.evidence[(evidence.ref, evidence.guarantee)] = (
            invocation.id,
            capability,
            call_id,
        )

        mutation = None
        if capability.mutation:
            mutation = MutationRecord(
                CommitState.COMMITTED,
                Receipt(
                    f"receipt:{invocation.id}:{call_id}",
                    invocation.id,
                    call_id,
                    capability.owner_id,
                    capability.capability_id,
                ),
            )
        return HostResult(
            CallStatus.OK,
            output,
            (evidence,),
            mutation,
            dispatched=True,
        )

    def verify_evidence(self, invocation, capability, call_id, evidence):
        expected = (invocation.id, capability, call_id)
        if self.evidence.get((evidence.ref, evidence.guarantee)) != expected:
            return False
        if capability.callable_id == "SSM.SIGNAL_UE_AN":
            return bool(self.callback_evidence)
        return True


def capabilities(specs, owner_id):
    return {
        capability_id: Capability(owner_id, capability_id, callable_id, mutation)
        for capability_id, callable_id, mutation in specs
    }


def create_invocation(invocation_id="create-invocation"):
    request = CREATE_CONTRACT.EstablishmentRequest(
        pduSessionId=1,
        pti=7,
        requestType=1,
        dnn="internet",
        sNssai=CREATE_CONTRACT.SNssai(sst=1, sd="010203"),
        servingPlmn=CREATE_CONTRACT.ServingPlmn(mcc="001", mnc="01"),
        requestedPduSessionType="IPV4",
        requestedSscMode=1,
    )
    return Invocation(
        invocation_id,
        "test.nsmf.create",
        request,
        Subject(SUPI),
        64,
    )


def modify_invocation():
    request = MODIFY_CONTRACT.ModifyRequest(
        pduSessionId=1,
        entryKind="UE_INITIATED",
    )
    return Invocation(
        "modify-invocation",
        "test.nsmf.modify",
        request,
        Subject(SUPI),
        64,
    )


def modify_host_outputs(state):
    parsed = {"requested_kind": "qos_flow_descriptions", **QOS_TARGET}
    applied = {"qos_delta_state": state, **QOS_TARGET}
    if state == "APPLIED":
        applied["n1n2_dispatched"] = "1"
    return (
        {
            "SSM.PARSE_N1_MODIFY": parsed,
            "UPN.MODIFY_QOS_DELTA": applied,
        },
        {
            "SSM.PARSE_N1_MODIFY": "ssm.n1-modify-parsed",
            "UPN.MODIFY_QOS_DELTA": "upn.qos-delta-applied",
        },
    )


def run_modify(state):
    bound = capabilities(MODIFY_CONTRACT.CAPABILITY_SPECS, MODIFY_CONTRACT.OWNER_ID)
    contract = MODIFY_CONTRACT.build_contract(
        "test.nsmf.modify", bound, MODIFY_PROCEDURE.GOAL_CHECKS
    )
    outputs, guarantees = modify_host_outputs(state)
    host = MASHost(outputs, guarantees)
    result = run_procedure(
        MODIFY_PROCEDURE.main,
        host=host,
        invocation=modify_invocation(),
        contract=contract,
        installed_capabilities=tuple(bound.values()),
    )
    return result, host, bound


def test_create_preserves_all_thirteen_owner_occurrences_and_same_run_callback():
    binding = ContinuationBinding(
        "create-invocation",
        "create-run",
        "create-trigger",
        "signal-ue-and-access-network",
        "signal-transaction",
        SessionScope("sm-context-1", SUPI, 1, 3),
    )
    gate = Continuation(
        binding,
        (CallbackKind.N2_SETUP_RESPONSE,),
        timeout=2,
    )
    bound = capabilities(CREATE_CONTRACT.CAPABILITY_SPECS, CREATE_CONTRACT.OWNER_ID)
    contract = CREATE_CONTRACT.build_contract(
        "test.nsmf.create", bound, CREATE_PROCEDURE.GOAL_CHECKS
    )
    host = MASHost(CREATE_OUTPUTS, CREATE_GUARANTEES, continuation=gate)
    invocation = create_invocation()

    with ThreadPoolExecutor(max_workers=1) as workers:
        pending = workers.submit(
            run_procedure,
            CREATE_PROCEDURE.main,
            host=host,
            invocation=invocation,
            contract=contract,
            installed_capabilities=tuple(bound.values()),
        )
        assert host.signal_started.wait(2)
        assert not pending.done()
        callback = VerifiedCallback(
            binding,
            CallbackKind.N2_SETUP_RESPONSE,
            "callback:n2-setup-response",
        )
        assert gate.deliver(callback) is DeliveryStatus.ACCEPTED
        result = pending.result(timeout=2)

    assert result.outcome.status is RunStatus.SUCCEEDED
    assert result.actions_used == 13
    assert result.action_budget == 32
    assert [call[2] for call in host.calls] == [
        callable_id for _, callable_id, _ in CREATE_CONTRACT.CAPABILITY_SPECS
    ]
    assert [call[1] for call in host.calls] == list(range(1, 14))
    assert {call[0] for call in host.calls} == {invocation.id}
    assert host.calls[10][3]["ue_identity"] == SUPI
    assert host.callback_evidence == ["callback:n2-setup-response"]
    assert len(result.outcome.mutations) == 13
    assert all(
        mutation.state is CommitState.COMMITTED for mutation in result.outcome.mutations
    )


def test_create_callback_timeout_preserves_unknown_mutation_and_stops_later_nodes():
    binding = ContinuationBinding(
        "create-timeout-invocation",
        "create-timeout-run",
        "create-timeout-trigger",
        "signal-ue-and-access-network",
        "signal-timeout-transaction",
        SessionScope("sm-context-2", SUPI, 1, 4),
    )
    gate = Continuation(
        binding,
        (CallbackKind.N2_SETUP_RESPONSE,),
        timeout=0.01,
    )
    bound = capabilities(CREATE_CONTRACT.CAPABILITY_SPECS, CREATE_CONTRACT.OWNER_ID)
    contract = CREATE_CONTRACT.build_contract(
        "test.nsmf.create", bound, CREATE_PROCEDURE.GOAL_CHECKS
    )
    host = MASHost(CREATE_OUTPUTS, CREATE_GUARANTEES, continuation=gate)
    result = run_procedure(
        CREATE_PROCEDURE.main,
        host=host,
        invocation=create_invocation("create-timeout-invocation"),
        contract=contract,
        installed_capabilities=tuple(bound.values()),
    )

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert host.continuation_status is WaitStatus.TIMED_OUT
    assert result.outcome.reason == WaitStatus.TIMED_OUT.value
    assert len(host.calls) == 11
    assert result.actions_used == 11
    assert result.outcome.mutations[-1].state is CommitState.OUTCOME_UNKNOWN
    assert result.outcome.mutations[-1].receipt.call_id == 11
    assert [call[2] for call in host.calls][-1] == "SSM.SIGNAL_UE_AN"


def test_modify_applied_preserves_exact_six_field_qos_target():
    result, host, _ = run_modify("APPLIED")

    assert result.outcome.status is RunStatus.SUCCEEDED
    assert result.actions_used == 2
    assert result.action_budget == 16
    assert [call[2] for call in host.calls] == [
        "SSM.PARSE_N1_MODIFY",
        "UPN.MODIFY_QOS_DELTA",
    ]
    parse_args = host.calls[0][3]
    apply_args = host.calls[1][3]
    assert "n1" not in parse_args and "raw_n1" not in parse_args
    assert {key: apply_args[key] for key in QOS_TARGET} == QOS_TARGET
    assert apply_args["qos_flows_delta"] == "1"
    assert result.outcome.mutations[0].receipt.call_id == 2


def test_modify_already_accepts_exact_existing_target_without_n1n2_dispatch():
    result, host, _ = run_modify("ALREADY")

    assert result.outcome.status is RunStatus.SUCCEEDED
    applied = host.calls[1][3]
    assert applied["qos_flows_delta"] == "1"
    assert "n1n2_dispatched" not in host.outputs["UPN.MODIFY_QOS_DELTA"]
    assert result.outcome.mutations[0].state is CommitState.COMMITTED
    assert result.outcome.mutations[0].receipt.call_id == 2


def test_modify_mismatched_qos_target_cannot_pass_goal():
    outputs, guarantees = modify_host_outputs("APPLIED")
    outputs["UPN.MODIFY_QOS_DELTA"]["five_qi"] = "9"
    bound = capabilities(MODIFY_CONTRACT.CAPABILITY_SPECS, MODIFY_CONTRACT.OWNER_ID)
    contract = MODIFY_CONTRACT.build_contract(
        "test.nsmf.modify", bound, MODIFY_PROCEDURE.GOAL_CHECKS
    )
    host = MASHost(outputs, guarantees)
    result = run_procedure(
        MODIFY_PROCEDURE.main,
        host=host,
        invocation=modify_invocation(),
        contract=contract,
        installed_capabilities=tuple(bound.values()),
    )

    assert result.outcome.status is RunStatus.SAFE_STOPPED
    assert result.outcome.reason == "CHECK_FAILED"
    assert len(host.calls) == 2
    assert result.outcome.mutations[0].state is CommitState.COMMITTED
