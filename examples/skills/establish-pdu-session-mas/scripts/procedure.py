"""Deterministic 13-Operation PDU Session establishment Procedure.

All external effects go through declared Owner Capabilities. The Host owns
receipt validation, Evidence validation, and the asynchronous SSM continuation.
"""

from collections.abc import Mapping

from ca_runtime import (
    CallResult,
    CallStatus,
    ExecutionOutcome,
    Verdict,
    check,
    node,
    procedure,
)

from .when import INITIAL_REQUEST


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _text(result: object, key: str) -> str | None:
    value = _mapping(result).get(key)
    return value if isinstance(value, str) else None


def _nonempty(result: object, key: str) -> bool:
    value = _text(result, key)
    return value is not None and bool(value)


@check
def request_supported(supi: str, request: object) -> Verdict:
    """Fail closed unless the Host supplies trusted N1-derived profile facts."""
    if (
        not isinstance(supi, str)
        or not supi
        or getattr(request, "requestType", None) != INITIAL_REQUEST
        or type(getattr(request, "pduSessionId", None)) is not int
        or not 1 <= request.pduSessionId <= 15
        or not isinstance(getattr(request, "dnn", None), str)
        or not request.dnn
        or getattr(request, "sNssai", None) is None
    ):
        return Verdict.FAIL

    # These are not fields in the SmContextCreateData JSON component. They must
    # come from a trusted Host/Codec fact; the Skill never parses N1 itself.
    profile = getattr(request, "profile", None)
    if profile is None:
        return Verdict.UNKNOWN
    if (
        getattr(profile, "requestedPduSessionType", None) != "IPV4"
        or getattr(profile, "requestedSscMode", None) != 1
    ):
        return Verdict.FAIL
    return Verdict.PASS


@check
def subscription_validated(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "sub_summary") == "ok" else Verdict.FAIL


@check
def secondary_auth_skipped(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "phase") == "SKIPPED" else Verdict.FAIL


@check
def context_created(result: object) -> Verdict:
    return (
        Verdict.PASS
        if _text(result, "lifecycle") == "OPERATIONAL"
        and _nonempty(result, "session_keys")
        else Verdict.FAIL
    )


@check
def uecm_registered(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "uecm_registered") == "1" else Verdict.FAIL


@check
def policy_association_created(result: object) -> Verdict:
    association_id = _text(result, "policy_assoc_id")
    return (
        Verdict.PASS
        if association_id is not None and association_id not in ("", "bound")
        else Verdict.FAIL
    )


@check
def anchor_selected(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "up_anchor") == "1" else Verdict.FAIL


@check
def address_allocated(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "ue_addr") == "1" else Verdict.FAIL


@check
def policy_updated(result: object) -> Verdict:
    association_id = _text(result, "policy_assoc_id")
    return (
        Verdict.PASS
        if association_id is not None and association_id not in ("", "bound")
        else Verdict.FAIL
    )


@check
def charging_step_completed(result: object) -> Verdict:
    # Owner 1.6.0 guarantees only the local skipped-step marker here.
    return Verdict.PASS if _text(result, "charging_ref") == "1" else Verdict.FAIL


@check
def n4_session_established(result: object) -> Verdict:
    n4_seid = _text(result, "n4_seid")
    return (
        Verdict.PASS
        if _text(result, "est_done") == "1" and n4_seid not in (None, "", "0")
        else Verdict.FAIL
    )


@check
def access_network_ready(result: object) -> Verdict:
    return (
        Verdict.PASS
        if _text(result, "an_tunnel") == "1"
        and _nonempty(result, "an_tunnel_teid")
        and _nonempty(result, "an_tunnel_ip")
        else Verdict.FAIL
    )


@check
def n3_synchronized(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "n3_synced") == "1" else Verdict.FAIL


@check
def establishment_event_recorded(result: object) -> Verdict:
    return Verdict.PASS if _text(result, "last_event") == "1" else Verdict.FAIL


@check
def establishment_goal(event: object) -> Verdict:
    """Terminal Owner evidence; the 12 earlier step gates already passed."""
    return establishment_event_recorded(event)


def _run_step(
    ctx,
    capability_id: str,
    guarantee: str,
    predicate,
    arguments: Mapping[str, object],
) -> CallResult | ExecutionOutcome:
    result = ctx.operation(ctx.capability(capability_id), **arguments)
    if result.status is not CallStatus.OK:
        return ctx.stop()
    verdict = ctx.postcondition(
        predicate,
        evidence={"result": (result, guarantee)},
        goal=False,
    )
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return result


@node
def validate_sm_subscription(ctx) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.sc.subscription.validate",
        "sc.subscription-validated",
        subscription_validated,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "dnn": request.dnn,
            "sNssai": request.sNssai,
        },
    )


@node
def skip_secondary_authentication(ctx) -> CallResult | ExecutionOutcome:
    return _run_step(
        ctx,
        "mas.saa.secondary.auth",
        "saa.secondary-auth-disposition",
        secondary_auth_skipped,
        {"ue_identity": ctx.subject.supi, "required": "0"},
    )


@node
def create_sm_context(ctx, subscription: CallResult) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.sc.context.create",
        "sc.context-created",
        context_created,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "dnn": request.dnn,
            "sNssai": request.sNssai,
            "subSummary": subscription.output["sub_summary"],
        },
    )


@node
def register_uecm(ctx, context: CallResult) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.sc.uecm.register",
        "sc.uecm-registered",
        uecm_registered,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "sessionKeys": context.output["session_keys"],
        },
    )


@node
def create_sm_policy(ctx, context: CallResult) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.pa.sm.policy.create",
        "pa.policy-association-created",
        policy_association_created,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "dnn": request.dnn,
            "sNssai": request.sNssai,
            "pduSessionType": "IPV4",
            "sessionKeys": context.output["session_keys"],
        },
    )


@node
def decide_upf_anchor(ctx) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.ups.anchor.decide",
        "ups.anchor-selected",
        anchor_selected,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "dnn": request.dnn,
            "sNssai": request.sNssai,
        },
    )


@node
def allocate_ue_address(ctx, anchor: CallResult) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.iam.address.allocate",
        "iam.address-allocated",
        address_allocated,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "dnn": request.dnn,
            "allocator": "LOCAL_POOL",
            "upAnchorReady": anchor.output["up_anchor"],
        },
    )


@node
def update_sm_policy(
    ctx, context: CallResult, policy_created: CallResult, address: CallResult
) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.pa.sm.policy.update",
        "pa.policy-updated",
        policy_updated,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "dnn": request.dnn,
            "sNssai": request.sNssai,
            "pduSessionType": "IPV4",
            "sessionKeys": context.output["session_keys"],
            "ueAddrAllocated": address.output["ue_addr"],
            "policyAssociationId": policy_created.output["policy_assoc_id"],
        },
    )


@node
def complete_charging_step(ctx) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.ca.charging.create",
        "ca.charging-step-skipped",
        charging_step_completed,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "ratingGroupRefs": "default",
        },
    )


@node
def create_n4_session(
    ctx, anchor: CallResult, address: CallResult, policy: CallResult
) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.upn.up.session.create",
        "upn.n4-session-established",
        n4_session_established,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "upIntent": policy.output["up_intent"],
            "upAnchorReady": anchor.output["up_anchor"],
            "ueAddrAllocated": address.output["ue_addr"],
            "dnn": request.dnn,
            "sNssai": request.sNssai,
            "pduSessionType": "IPV4",
        },
    )


@node
def signal_ue_and_an(
    ctx, context: CallResult, address: CallResult, n4: CallResult
) -> CallResult | ExecutionOutcome:
    request = ctx.input
    # The Host may wait for the matching N1/N2 completion inside this single
    # Owner call. It must resume this Invocation; the Skill creates no new Run.
    return _run_step(
        ctx,
        "mas.ssm.ue.an.signal",
        "ssm.access-network-ready",
        access_network_ready,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "sessionKeys": context.output["session_keys"],
            "ueAddrAllocated": address.output["ue_addr"],
            "n4Seid": n4.output["n4_seid"],
        },
    )


@node
def synchronize_n3(
    ctx, access_network: CallResult, n4: CallResult
) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.upn.up.session.modify",
        "upn.n3-synchronized",
        n3_synchronized,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "anTunnelTeid": access_network.output["an_tunnel_teid"],
            "anTunnelIp": access_network.output["an_tunnel_ip"],
            "n4Seid": n4.output["n4_seid"],
        },
    )


@node
def record_establishment_event(
    ctx, context: CallResult
) -> CallResult | ExecutionOutcome:
    request = ctx.input
    return _run_step(
        ctx,
        "mas.se.establishment-event.record",
        "se.establishment-event-recorded",
        establishment_event_recorded,
        {
            "ue_identity": ctx.subject.supi,
            "psi": request.pduSessionId,
            "event": "ESTABLISHED",
            "sessionKeys": context.output["session_keys"],
        },
    )


@node
def verify_establishment_goal(
    ctx, event: CallResult
) -> ExecutionOutcome:
    # Earlier Owner guarantees are checked immediately after their own calls.
    # Re-check only the terminal event here: the Owner evidence has a 10 s
    # freshness bound and earlier evidence may legitimately age during SSM wait.
    verdict = ctx.postcondition(
        establishment_goal,
        evidence={"event": (event, "se.establishment-event-recorded")},
        goal=True,
    )
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return ctx.succeed()


@procedure
def main(ctx) -> ExecutionOutcome:
    if (
        ctx.precondition(
            request_supported,
            supi=ctx.subject.supi,
            request=ctx.input,
        )
        is not Verdict.PASS
    ):
        return ctx.stop()

    subscription = validate_sm_subscription(ctx)
    if isinstance(subscription, ExecutionOutcome):
        return subscription
    secondary_auth = skip_secondary_authentication(ctx)
    if isinstance(secondary_auth, ExecutionOutcome):
        return secondary_auth
    context = create_sm_context(ctx, subscription)
    if isinstance(context, ExecutionOutcome):
        return context
    uecm = register_uecm(ctx, context)
    if isinstance(uecm, ExecutionOutcome):
        return uecm
    policy_created = create_sm_policy(ctx, context)
    if isinstance(policy_created, ExecutionOutcome):
        return policy_created
    anchor = decide_upf_anchor(ctx)
    if isinstance(anchor, ExecutionOutcome):
        return anchor
    address = allocate_ue_address(ctx, anchor)
    if isinstance(address, ExecutionOutcome):
        return address
    policy_updated_result = update_sm_policy(ctx, context, policy_created, address)
    if isinstance(policy_updated_result, ExecutionOutcome):
        return policy_updated_result
    charging = complete_charging_step(ctx)
    if isinstance(charging, ExecutionOutcome):
        return charging
    n4 = create_n4_session(ctx, anchor, address, policy_updated_result)
    if isinstance(n4, ExecutionOutcome):
        return n4
    access_network = signal_ue_and_an(ctx, context, address, n4)
    if isinstance(access_network, ExecutionOutcome):
        return access_network
    n3 = synchronize_n3(ctx, access_network, n4)
    if isinstance(n3, ExecutionOutcome):
        return n3
    event = record_establishment_event(ctx, context)
    if isinstance(event, ExecutionOutcome):
        return event
    return verify_establishment_goal(ctx, event)
