"""Run the 16-Node MAS Create flow against a schema-shaped Fake Host."""

import sys
from dataclasses import dataclass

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

OWNER = "openamsm.smf.mas"
PROVIDER = "ca-client-tools.sbi"

NAS_DECODE = Capability(
    PROVIDER,
    "protocol.nas.5gsm.decode",
    "ca-client-tools.codec.nas.5gsm.decode",
    mutation=False,
)
CONTEXT_READ = Capability(
    PROVIDER,
    "openamsm.smf.mas.context.read",
    "ca-client-tools.openamsm.smf.mas.context.read",
    mutation=False,
)
SC_VALIDATE = Capability(
    OWNER, "mas.sc.subscription.validate", "SC.VALIDATE_SUBSCRIPTION", True
)
SAA_AUTH = Capability(OWNER, "mas.saa.secondary.auth", "SAA.SECONDARY_AUTH", True)
SC_CREATE = Capability(OWNER, "mas.sc.context.create", "SC.CREATE_SM_CONTEXT", True)
SC_REGISTER = Capability(OWNER, "mas.sc.uecm.register", "SC.REGISTER_UECM", True)
PA_CREATE = Capability(OWNER, "mas.pa.sm.policy.create", "PA.CREATE_SM_POLICY", True)
UPS_DECIDE = Capability(OWNER, "mas.ups.anchor.decide", "UPS.DECIDE_ANCHOR", True)
IAM_ALLOCATE = Capability(
    OWNER, "mas.iam.address.allocate", "IAM.ALLOCATE_ADDRESS", True
)
PA_UPDATE = Capability(OWNER, "mas.pa.sm.policy.update", "PA.UPDATE_SM_POLICY", True)
CA_CHARGING = Capability(OWNER, "mas.ca.charging.create", "CA.CREATE_CHARGING", True)
UPN_CREATE = Capability(
    OWNER, "mas.upn.up.session.create", "UPN.CREATE_UP_SESSION", True
)
SSM_SIGNAL = Capability(OWNER, "mas.ssm.ue.an.signal", "SSM.SIGNAL_UE_AN", True)
UPN_MODIFY = Capability(
    OWNER, "mas.upn.up.session.modify", "UPN.MODIFY_UP_SESSION", True
)
SE_EMIT = Capability(OWNER, "mas.se.establishment-event.record", "SE.EMIT_EVENTS", True)

CAPABILITIES = (
    NAS_DECODE,
    SC_VALIDATE,
    SAA_AUTH,
    SC_CREATE,
    SC_REGISTER,
    PA_CREATE,
    UPS_DECIDE,
    IAM_ALLOCATE,
    PA_UPDATE,
    CA_CHARGING,
    UPN_CREATE,
    SSM_SIGNAL,
    UPN_MODIFY,
    SE_EMIT,
    CONTEXT_READ,
)

GUARANTEES = {
    SC_VALIDATE.callable_id: "sc.subscription-validated",
    SAA_AUTH.callable_id: "saa.secondary-auth-disposition",
    SC_CREATE.callable_id: "sc.context-created",
    SC_REGISTER.callable_id: "sc.uecm-registered",
    PA_CREATE.callable_id: "pa.policy-association-created",
    UPS_DECIDE.callable_id: "ups.anchor-selected",
    IAM_ALLOCATE.callable_id: "iam.address-allocated",
    PA_UPDATE.callable_id: "pa.policy-updated",
    CA_CHARGING.callable_id: "ca.charging-step-skipped",
    UPN_CREATE.callable_id: "upn.n4-session-established",
    SSM_SIGNAL.callable_id: "ssm.access-network-ready",
    UPN_MODIFY.callable_id: "upn.n3-synchronized",
    SE_EMIT.callable_id: "se.establishment-event-recorded",
    NAS_DECODE.callable_id: "nas.5gsm.decode-qualified",
    CONTEXT_READ.callable_id: "mas.context-read",
}


@dataclass(frozen=True)
class CreateRequest:
    supi: str
    pduSessionId: int
    dnn: str
    sNssai: dict
    pduSessionType: str


@check
def request_admitted(supi, pduSessionId, dnn, sNssai):
    valid = (
        isinstance(supi, str)
        and supi.startswith("imsi-")
        and type(pduSessionId) is int
        and 1 <= pduSessionId <= 15
        and isinstance(dnn, str)
        and bool(dnn)
        and isinstance(sNssai, dict)
        and {"sst", "sd"} <= set(sNssai)
    )
    return Verdict.PASS if valid else Verdict.FAIL


@check
def n1_create_request(decoded):
    valid = (
        decoded.get("protocol") == "NAS_5GSM"
        and decoded.get("status") == "SUCCESS"
        and decoded.get("messageType") == "PDU_SESSION_ESTABLISHMENT_REQUEST"
        and decoded.get("lifecycle") == "CREATE"
        and decoded.get("direction") == "UE_TO_NETWORK"
        and decoded.get("qualification", {}).get("qualified") is True
        and decoded.get("projection", {}).get("pduSessionType") == 1
    )
    return Verdict.PASS if valid else Verdict.FAIL


@check
def owner_result_present(result):
    return Verdict.PASS if isinstance(result, dict) and bool(result) else Verdict.FAIL


@check
def context_established(context):
    ready = (
        context.get("masId") == "SC"
        and context.get("status") == "AVAILABLE"
        and context.get("context", {}).get("lifecycle") == "ESTABLISHED"
    )
    return Verdict.PASS if ready else Verdict.FAIL


def _route_call_error(ctx, result):
    if result.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    if result.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    if result.call_status is not CallStatus.OK:
        ctx.next(failed)


def _route_verdict(ctx, verdict):
    if verdict is Verdict.FAIL:
        ctx.next(failed)
    if verdict is not Verdict.PASS:
        ctx.next(unresolved)


def _owner_mutation(ctx, capability, bind, guarantee, target, **arguments):
    result = ctx.use(capability, bind=bind, **arguments)
    _route_call_error(ctx, result)
    verdict = ctx.postcondition(
        owner_result_present,
        evidence={"result": (result.call_result, guarantee)},
        goal=False,
    )
    _route_verdict(ctx, verdict)
    ctx.next(target)


@node(entry=True)
def admit_request(ctx):
    verdict = ctx.precondition(
        request_admitted,
        supi=ctx.input.supi,
        pduSessionId=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
    )
    _route_verdict(ctx, verdict)
    ctx.next(decode_n1)


@node
def decode_n1(ctx):
    decoded = ctx.use(NAS_DECODE, bind="decoded")
    _route_call_error(ctx, decoded)
    if decoded.header.get("pduSessionIdentity") != ctx.input.pduSessionId:
        ctx.next(failed)
    if ctx.input.pduSessionType != "IPV4":
        ctx.next(failed)
    verdict = ctx.postcondition(
        n1_create_request,
        evidence={
            "decoded": (
                decoded.call_result,
                GUARANTEES[NAS_DECODE.callable_id],
            )
        },
        goal=False,
    )
    _route_verdict(ctx, verdict)
    ctx.next(validate_subscription)


@node
def validate_subscription(ctx):
    _owner_mutation(
        ctx,
        SC_VALIDATE,
        "validation",
        GUARANTEES[SC_VALIDATE.callable_id],
        secondary_auth,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
    )


@node
def secondary_auth(ctx):
    _owner_mutation(
        ctx,
        SAA_AUTH,
        "auth",
        GUARANTEES[SAA_AUTH.callable_id],
        create_context,
        ue_identity=ctx.input.supi,
        required=validate_subscription.validation.output.get(
            "secondary_auth_required", "0"
        ),
    )


@node
def create_context(ctx):
    _owner_mutation(
        ctx,
        SC_CREATE,
        "context",
        GUARANTEES[SC_CREATE.callable_id],
        register_uecm,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
        subSummary=validate_subscription.validation.sub_summary,
    )


@node
def register_uecm(ctx):
    _owner_mutation(
        ctx,
        SC_REGISTER,
        "uecm",
        GUARANTEES[SC_REGISTER.callable_id],
        create_policy,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        sessionKeys=create_context.context.session_keys,
    )


@node
def create_policy(ctx):
    _owner_mutation(
        ctx,
        PA_CREATE,
        "policy",
        GUARANTEES[PA_CREATE.callable_id],
        decide_anchor,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
        pduSessionType=ctx.input.pduSessionType,
        sessionKeys=create_context.context.session_keys,
    )


@node
def decide_anchor(ctx):
    _owner_mutation(
        ctx,
        UPS_DECIDE,
        "anchor",
        GUARANTEES[UPS_DECIDE.callable_id],
        allocate_address,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
    )


@node
def allocate_address(ctx):
    _owner_mutation(
        ctx,
        IAM_ALLOCATE,
        "address",
        GUARANTEES[IAM_ALLOCATE.callable_id],
        update_policy,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        allocator="LOCAL_POOL",
        upAnchorReady=decide_anchor.anchor.up_anchor,
    )


@node
def update_policy(ctx):
    _owner_mutation(
        ctx,
        PA_UPDATE,
        "policy",
        GUARANTEES[PA_UPDATE.callable_id],
        create_charging,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
        pduSessionType=ctx.input.pduSessionType,
        sessionKeys=create_context.context.session_keys,
        ueAddrAllocated=allocate_address.address.ue_addr,
        policyAssociationId=create_policy.policy.policy_assoc_id,
    )


@node
def create_charging(ctx):
    _owner_mutation(
        ctx,
        CA_CHARGING,
        "charging",
        GUARANTEES[CA_CHARGING.callable_id],
        create_user_plane,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        ratingGroupRefs="default",
    )


@node
def create_user_plane(ctx):
    _owner_mutation(
        ctx,
        UPN_CREATE,
        "user_plane",
        GUARANTEES[UPN_CREATE.callable_id],
        signal_access,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        upIntent=update_policy.policy.up_intent,
        upAnchorReady=decide_anchor.anchor.up_anchor,
        ueAddrAllocated=allocate_address.address.ue_addr,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
        pduSessionType=ctx.input.pduSessionType,
    )


@node
def signal_access(ctx):
    _owner_mutation(
        ctx,
        SSM_SIGNAL,
        "signal",
        GUARANTEES[SSM_SIGNAL.callable_id],
        activate_forwarding,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        sessionKeys=create_context.context.session_keys,
        ueAddrAllocated=allocate_address.address.ue_addr,
        n4Seid=create_user_plane.user_plane.n4_seid,
    )


@node
def activate_forwarding(ctx):
    _owner_mutation(
        ctx,
        UPN_MODIFY,
        "forwarding",
        GUARANTEES[UPN_MODIFY.callable_id],
        emit_events,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        anTunnelTeid=signal_access.signal.an_tunnel_teid,
        anTunnelIp=signal_access.signal.an_tunnel_ip,
        n4Seid=create_user_plane.user_plane.n4_seid,
    )


@node
def emit_events(ctx):
    _owner_mutation(
        ctx,
        SE_EMIT,
        "events",
        GUARANTEES[SE_EMIT.callable_id],
        confirm_context,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        event="ESTABLISHED",
        sessionKeys=create_context.context.session_keys,
    )


@node
def confirm_context(ctx):
    context = ctx.use(
        CONTEXT_READ,
        bind="context",
        supi=ctx.input.supi,
        pduSessionId=ctx.input.pduSessionId,
        contextKind="sc",
    )
    _route_call_error(ctx, context)
    verdict = ctx.postcondition(context_established, observation=context.call_result)
    _route_verdict(ctx, verdict)
    ctx.succeed()


@node
def failed(ctx):
    ctx.fail("MAS_CREATE_FAILED")


@node
def unresolved(ctx):
    ctx.unknown("MAS_CREATE_UNRESOLVED")


@node
def safe_stopped(ctx):
    ctx.stop()


class FakeMasHost:
    def __init__(self):
        self.calls = []
        self.verified_evidence = []
        self.outputs = {
            SC_VALIDATE.callable_id: {
                "validated": "true",
                "sub_summary": "subscriber-summary",
                "secondary_auth_required": "0",
            },
            SAA_AUTH.callable_id: {"phase": "NOT_REQUIRED"},
            SC_CREATE.callable_id: {
                "session_keys": "session-keys",
                "lifecycle": "CREATED",
                "sm_context_ref": "sm-context-1",
            },
            SC_REGISTER.callable_id: {"uecm_registered": "true"},
            PA_CREATE.callable_id: {
                "up_intent": "up-intent",
                "authorized_qos": "authorized-qos",
                "policy_assoc_id": "policy-1",
            },
            UPS_DECIDE.callable_id: {"up_anchor": "up-anchor"},
            IAM_ALLOCATE.callable_id: {"ue_addr": "10.0.0.1"},
            PA_UPDATE.callable_id: {
                "up_intent": "up-intent-updated",
                "authorized_qos": "authorized-qos-updated",
                "policy_assoc_id": "policy-1",
            },
            # The published Owner guarantee is "ca.charging-step-skipped".
            # This token does not claim charging provisioning occurred.
            CA_CHARGING.callable_id: {"charging_ref": "charging-step-skipped"},
            UPN_CREATE.callable_id: {"n4_seid": "n4-1", "est_done": "true"},
            SSM_SIGNAL.callable_id: {
                "an_tunnel": "ready",
                "an_tunnel_teid": "teid-1",
                "an_tunnel_ip": "192.0.2.1",
                "ran_teid": "ran-1",
            },
            UPN_MODIFY.callable_id: {"n3_synced": "true", "n4_seid": "n4-1"},
            SE_EMIT.callable_id: {"last_event": "ESTABLISHED"},
        }
        self.decode_output = {
            "protocol": "NAS_5GSM",
            "status": "SUCCESS",
            "messageType": "PDU_SESSION_ESTABLISHMENT_REQUEST",
            "messageTypeCode": 193,
            "lifecycle": "CREATE",
            "direction": "UE_TO_NETWORK",
            "rawLength": 16,
            "header": {
                "extendedProtocolDiscriminator": 46,
                "pduSessionIdentity": 10,
                "procedureTransactionIdentity": 1,
            },
            "projection": {"pduSessionType": 1},
            "ies": [],
            "qualification": {
                "complete": True,
                "qualified": True,
                "rawPreserved": True,
                "structuralParse": True,
                "projectionValid": True,
                "reencodeEligible": True,
                "reencodeVerified": True,
                "extensionRisk": False,
                "consumedBits": 128,
                "totalBits": 128,
                "ieToDo": [],
            },
            "diagnostics": [],
        }
        self.context_output = {
            "masId": "SC",
            "status": "AVAILABLE",
            "key": {"supi": "imsi-001010000000001", "psi": 10},
            "context": {
                "lifecycle": "ESTABLISHED",
                "sessionKeys": "session-keys",
            },
        }

    def invoke(self, invocation, capability, call_id, arguments):
        self.calls.append(
            {
                "callable_id": capability.callable_id,
                "mutation": capability.mutation,
                "arguments": dict(arguments),
            }
        )
        if capability is NAS_DECODE:
            output = self.decode_output
        elif capability is CONTEXT_READ:
            output = self.context_output
        else:
            output = self.outputs[capability.callable_id]

        evidence = EvidenceRef(
            f"evidence-{call_id}", GUARANTEES[capability.callable_id]
        )
        mutation = None
        if capability.mutation:
            receipt = Receipt(
                f"receipt-{call_id}",
                invocation.id,
                call_id,
                capability.owner_id,
                capability.capability_id,
            )
            mutation = MutationRecord(CommitState.COMMITTED, receipt)
        return HostResult(
            CallStatus.OK,
            output,
            (evidence,),
            mutation=mutation,
            dispatched=True,
        )

    def verify_evidence(self, invocation, capability, call_id, evidence):
        self.verified_evidence.append((capability.callable_id, evidence.guarantee))
        return (
            evidence.ref == f"evidence-{call_id}"
            and evidence.guarantee == GUARANTEES[capability.callable_id]
        )


def test_mas_create_runs_all_sixteen_nodes_with_real_contract_field_names():
    request = CreateRequest(
        supi="imsi-001010000000001",
        pduSessionId=10,
        dnn="internet",
        sNssai={"sst": 1, "sd": "010203"},
        pduSessionType="IPV4",
    )
    invocation = Invocation(
        "mas-create-node-run",
        "pdu_session.create",
        request,
        Subject(request.supi),
        20,
    )
    contract = SkillContract(
        "pdu_session.create",
        CreateRequest,
        CAPABILITIES,
        (context_established,),
        max_actions=20,
    )
    host = FakeMasHost()

    report = run_nodes(
        sys.modules[__name__],
        host=host,
        invocation=invocation,
        contract=contract,
        installed_capabilities=CAPABILITIES,
    )

    expected_nodes = [
        "admit_request",
        "decode_n1",
        "validate_subscription",
        "secondary_auth",
        "create_context",
        "register_uecm",
        "create_policy",
        "decide_anchor",
        "allocate_address",
        "update_policy",
        "create_charging",
        "create_user_plane",
        "signal_access",
        "activate_forwarding",
        "emit_events",
        "confirm_context",
    ]
    expected_calls = [
        NAS_DECODE.callable_id,
        SC_VALIDATE.callable_id,
        SAA_AUTH.callable_id,
        SC_CREATE.callable_id,
        SC_REGISTER.callable_id,
        PA_CREATE.callable_id,
        UPS_DECIDE.callable_id,
        IAM_ALLOCATE.callable_id,
        PA_UPDATE.callable_id,
        CA_CHARGING.callable_id,
        UPN_CREATE.callable_id,
        SSM_SIGNAL.callable_id,
        UPN_MODIFY.callable_id,
        SE_EMIT.callable_id,
        CONTEXT_READ.callable_id,
    ]

    assert report.outcome.status is RunStatus.SUCCEEDED
    assert [record.name for record in report.nodes] == expected_nodes
    assert report.nodes[-1].status == "TERMINATED"
    assert all(record.status == "TRANSFERRED" for record in report.nodes[:-1])
    assert [call["callable_id"] for call in host.calls] == expected_calls
    assert report.actions_used == 15
    assert len(report.outcome.mutations) == 13
    assert all(
        mutation.state is CommitState.COMMITTED and mutation.receipt is not None
        for mutation in report.outcome.mutations
    )
    assert len(host.verified_evidence) == 15

    calls = {call["callable_id"]: call for call in host.calls}
    assert calls[NAS_DECODE.callable_id]["arguments"] == {}
    assert calls[SC_CREATE.callable_id]["arguments"]["subSummary"] == (
        "subscriber-summary"
    )
    assert calls[SC_REGISTER.callable_id]["arguments"]["sessionKeys"] == (
        "session-keys"
    )
    assert calls[PA_CREATE.callable_id]["arguments"]["sessionKeys"] == ("session-keys")
    assert calls[IAM_ALLOCATE.callable_id]["arguments"]["upAnchorReady"] == (
        "up-anchor"
    )
    assert calls[PA_UPDATE.callable_id]["arguments"]["ueAddrAllocated"] == ("10.0.0.1")
    assert calls[PA_UPDATE.callable_id]["arguments"]["policyAssociationId"] == (
        "policy-1"
    )
    assert calls[UPN_CREATE.callable_id]["arguments"]["upIntent"] == (
        "up-intent-updated"
    )
    assert calls[SSM_SIGNAL.callable_id]["arguments"]["n4Seid"] == "n4-1"
    assert calls[UPN_MODIFY.callable_id]["arguments"]["anTunnelTeid"] == "teid-1"
    assert calls[SE_EMIT.callable_id]["arguments"]["sessionKeys"] == ("session-keys")
    assert calls[CONTEXT_READ.callable_id]["arguments"] == {
        "supi": request.supi,
        "pduSessionId": request.pduSessionId,
        "contextKind": "sc",
    }
    assert sum(call["mutation"] for call in host.calls) == 13
