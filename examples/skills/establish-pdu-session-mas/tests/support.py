"""Test-only Host request and Owner fixtures for the Create Skill."""

from copy import deepcopy
from dataclasses import dataclass
from types import SimpleNamespace

from ca_runtime import (
    CallStatus,
    Capability,
    CommitState,
    EvidenceRef,
    HostResult,
    Invocation,
    MutationRecord,
    Receipt,
    Subject,
    run_procedure,
)

from scripts.contract import (
    CAPABILITY_BINDINGS,
    OWNER_ID,
    bind_contract,
)
from scripts.procedure import main
from scripts.when import EVENT_TYPE


@dataclass(frozen=True)
class VerifiedN1Profile:
    requestedPduSessionType: str
    requestedSscMode: int


@dataclass(frozen=True)
class CreateSmContextData:
    # Fields read from the Host-typed 3GPP request.
    supi: str
    pduSessionId: int
    dnn: str
    sNssai: dict[str, object]
    servingNfId: str
    servingNetwork: dict[str, object]
    requestType: str | None
    # Separate Host-verified facts; not part of the 3GPP JSON component.
    profile: VerifiedN1Profile | None


DEFAULT_PROFILE = VerifiedN1Profile("IPV4", 1)


def make_request(
    *,
    request_type: str | None = "INITIAL_REQUEST",
    profile: VerifiedN1Profile | None = DEFAULT_PROFILE,
) -> CreateSmContextData:
    return CreateSmContextData(
        supi="untrusted-request-supi",
        pduSessionId=5,
        dnn="internet",
        sNssai={"sst": 1, "sd": "010203"},
        servingNfId="smf-instance-001",
        servingNetwork={"mcc": "001", "mnc": "01"},
        requestType=request_type,
        profile=profile,
    )


def make_invocation(
    *,
    request: CreateSmContextData | None = None,
    request_type: str | None = "INITIAL_REQUEST",
    profile: VerifiedN1Profile | None = DEFAULT_PROFILE,
) -> Invocation:
    return Invocation(
        id="create-run-001",
        event_type=EVENT_TYPE,
        request=request or make_request(request_type=request_type, profile=profile),
        subject=Subject("imsi-001010000000001"),
    )


def make_event(request: CreateSmContextData | None, event_type: str = EVENT_TYPE):
    return SimpleNamespace(type=event_type, input=request)


CAPABILITIES = {
    capability_id: Capability(OWNER_ID, capability_id, callable_id, True)
    for capability_id, callable_id in CAPABILITY_BINDINGS
}
CONTRACT = bind_contract(CAPABILITIES, CreateSmContextData)

GUARANTEES = {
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

OUTPUTS = {
    "SC.VALIDATE_SUBSCRIPTION": {
        "validated": "1",
        "sub_summary": "ok",
    },
    "SAA.SECONDARY_AUTH": {"phase": "SKIPPED"},
    "SC.CREATE_SM_CONTEXT": {
        "session_keys": "session-keys-001",
        "lifecycle": "OPERATIONAL",
    },
    "SC.REGISTER_UECM": {"uecm_registered": "1"},
    "PA.CREATE_SM_POLICY": {
        "up_intent": "up-intent-001",
        "authorized_qos": "qos-authorized",
        "policy_assoc_id": "pcf-assoc-001",
    },
    "UPS.DECIDE_ANCHOR": {"up_anchor": "1"},
    "IAM.ALLOCATE_ADDRESS": {"ue_addr": "1"},
    "PA.UPDATE_SM_POLICY": {
        "up_intent": "up-intent-001",
        "authorized_qos": "qos-authorized",
        "policy_assoc_id": "pcf-assoc-001",
    },
    "CA.CREATE_CHARGING": {"charging_ref": "1"},
    "UPN.CREATE_UP_SESSION": {"n4_seid": "1001", "est_done": "1"},
    "SSM.SIGNAL_UE_AN": {
        "an_tunnel": "1",
        "an_tunnel_teid": "2001",
        "an_tunnel_ip": "192.0.2.10",
    },
    "UPN.MODIFY_UP_SESSION": {"n3_synced": "1"},
    "SE.EMIT_EVENTS": {"last_event": "1"},
}


class TestOwner:
    __test__ = False

    def __init__(
        self,
        *,
        fail_at: str | None = None,
        missing_receipt_at: str | None = None,
        invalid_evidence_at: str | None = None,
        output_overrides: dict[str, dict[str, object]] | None = None,
    ):
        self.fail_at = fail_at
        self.missing_receipt_at = missing_receipt_at
        self.invalid_evidence_at = invalid_evidence_at
        self.output_overrides = output_overrides or {}
        self.calls: list[dict[str, object]] = []
        self._evidence: dict[EvidenceRef, tuple[str, str, int]] = {}

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append(
            {
                "invocation_id": invocation.id,
                "call_id": call_id,
                "callable_id": capability.callable_id,
                "arguments": deepcopy(dict(arguments)),
            }
        )
        if capability.owner_id != OWNER_ID or capability.callable_id not in OUTPUTS:
            return HostResult(CallStatus.DENIED, reason="UNKNOWN_OWNER_CALLABLE")

        receipt = Receipt(
            ref=f"receipt:{invocation.id}:{call_id}",
            invocation_id=invocation.id,
            call_id=call_id,
            owner_id=capability.owner_id,
            capability_id=capability.capability_id,
        )
        if capability.callable_id == self.fail_at:
            mutation = MutationRecord(CommitState.NOT_COMMITTED, receipt)
            return HostResult(
                CallStatus.FAILED,
                mutation=mutation,
                reason="OWNER_REJECTED",
            )

        output = deepcopy(OUTPUTS[capability.callable_id])
        output.update(self.output_overrides.get(capability.callable_id, {}))
        evidence = EvidenceRef(
            ref=f"evidence:{invocation.id}:{call_id}",
            guarantee=GUARANTEES[capability.callable_id],
        )
        self._evidence[evidence] = (
            invocation.id,
            capability.capability_id,
            call_id,
        )
        mutation = (
            None
            if capability.callable_id == self.missing_receipt_at
            else MutationRecord(CommitState.COMMITTED, receipt)
        )
        return HostResult(CallStatus.OK, output, (evidence,), mutation)

    def verify_evidence(self, invocation, capability, call_id, evidence):
        if capability.callable_id == self.invalid_evidence_at:
            return False
        return self._evidence.get(evidence) == (
            invocation.id,
            capability.capability_id,
            call_id,
        )


def run_skill(
    *, owner: TestOwner | None = None, invocation: Invocation | None = None
):
    host = owner or TestOwner()
    selected_invocation = invocation or make_invocation()
    result = run_procedure(
        main,
        host=host,
        invocation=selected_invocation,
        contract=CONTRACT,
        installed_capabilities=tuple(CAPABILITIES.values()),
    )
    return host, result
