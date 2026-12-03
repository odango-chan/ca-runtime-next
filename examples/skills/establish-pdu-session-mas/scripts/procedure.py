"""Python Procedure port of the 13-occurrence MAS Create Skill."""

from collections.abc import Mapping

from ca_runtime import CallStatus, RunStatus, Verdict, check, node, procedure

SUBSCRIPTION = "mas.sc.subscription.validate"
SECONDARY_AUTH = "mas.saa.secondary.auth"
CREATE_CONTEXT = "mas.sc.context.create"
REGISTER_UECM = "mas.sc.uecm.register"
CREATE_POLICY = "mas.pa.sm.policy.create"
DECIDE_ANCHOR = "mas.ups.anchor.decide"
ALLOCATE_ADDRESS = "mas.iam.address.allocate"
UPDATE_POLICY = "mas.pa.sm.policy.update"
CREATE_CHARGING = "mas.ca.charging.create"
CREATE_UP_SESSION = "mas.upn.up.session.create"
SIGNAL_UE_AN = "mas.ssm.ue.an.signal"
MODIFY_UP_SESSION = "mas.upn.up.session.modify"
EMIT_EVENTS = "mas.se.events.emit"

SAFE_STOP_ROUTES = {
    "NOT_COMMITTED": RunStatus.SAFE_STOPPED,
    "FAILED": RunStatus.SAFE_STOPPED,
    "OUTCOME_UNKNOWN": RunStatus.SAFE_STOPPED,
    "DENIED": RunStatus.SAFE_STOPPED,
}
VALIDATE_SUBSCRIPTION_ROUTES = {
    "NOT_COMMITTED": RunStatus.SAFE_STOPPED,
    "FAILED": RunStatus.SAFE_STOPPED,
    "OUTCOME_UNKNOWN": RunStatus.UNRESOLVED,
    "DENIED": RunStatus.FAILED,
}
SECONDARY_AUTH_ROUTES = {
    "NOT_COMMITTED": RunStatus.FAILED,
    "FAILED": RunStatus.FAILED,
    "OUTCOME_UNKNOWN": RunStatus.UNRESOLVED,
    "DENIED": RunStatus.FAILED,
}


def _is_mapping(value: object) -> bool:
    return isinstance(value, Mapping)


def _operation(
    ctx,
    capability_id,
    predicate,
    guarantee,
    *,
    failure_routes=SAFE_STOP_ROUTES,
    on_fail=RunStatus.SAFE_STOPPED,
    on_unknown=RunStatus.SAFE_STOPPED,
    **arguments,
):
    result = ctx.operation(
        ctx.capability(capability_id),
        failure_routes=failure_routes,
        **arguments,
    )
    if result.status is not CallStatus.OK:
        return None
    if (
        ctx.postcondition(
            predicate,
            evidence={"result": (result, guarantee)},
            goal=False,
            on_fail=on_fail,
            on_unknown=on_unknown,
        )
        is not Verdict.PASS
    ):
        return None
    return result


def _s_nssai(request):
    value = {"sst": request.sNssai.sst}
    if request.sNssai.sd is not None:
        value["sd"] = request.sNssai.sd
    return value


@check
def request_supported(requestType, requestedPduSessionType, requestedSscMode):
    return (
        Verdict.PASS
        if requestType == 1
        and requestedPduSessionType == "IPV4"
        and requestedSscMode == 1
        else Verdict.FAIL
    )


@check
def subscription_validated(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("sub_summary") == "ok"
        else Verdict.FAIL
    )


@check
def secondary_auth_skipped(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("phase") == "SKIPPED"
        else Verdict.FAIL
    )


@check
def context_created(result):
    return (
        Verdict.PASS
        if _is_mapping(result)
        and result.get("lifecycle") == "OPERATIONAL"
        and result.get("session_keys") not in (None, "")
        else Verdict.FAIL
    )


@check
def uecm_registered(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("uecm_registered") == "1"
        else Verdict.FAIL
    )


@check
def policy_association_created(result):
    value = result.get("policy_assoc_id") if _is_mapping(result) else None
    return Verdict.PASS if value not in (None, "", "bound") else Verdict.FAIL


@check
def anchor_selected(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("up_anchor") == "1"
        else Verdict.FAIL
    )


@check
def address_allocated(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("ue_addr") == "1"
        else Verdict.FAIL
    )


@check
def policy_updated(result):
    value = result.get("policy_assoc_id") if _is_mapping(result) else None
    return Verdict.PASS if value not in (None, "", "bound") else Verdict.FAIL


@check
def charging_step_completed(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("charging_ref") == "1"
        else Verdict.FAIL
    )


@check
def n4_session_established(result):
    return (
        Verdict.PASS
        if _is_mapping(result)
        and result.get("est_done") == "1"
        and result.get("n4_seid") not in (None, "", "0")
        else Verdict.FAIL
    )


@check
def access_network_ready(result):
    return (
        Verdict.PASS
        if _is_mapping(result)
        and result.get("an_tunnel") == "1"
        and result.get("an_tunnel_teid") not in (None, "")
        and result.get("an_tunnel_ip") not in (None, "")
        else Verdict.FAIL
    )


@check
def n3_synchronized(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("n3_synced") == "1"
        else Verdict.FAIL
    )


@check
def establishment_event_recorded(result):
    return (
        Verdict.PASS
        if _is_mapping(result) and result.get("last_event") == "1"
        else Verdict.FAIL
    )


GOAL_CHECKS = (
    subscription_validated,
    secondary_auth_skipped,
    context_created,
    uecm_registered,
    policy_association_created,
    anchor_selected,
    address_allocated,
    policy_updated,
    charging_step_completed,
    n4_session_established,
    access_network_ready,
    n3_synchronized,
    establishment_event_recorded,
)


@node
def validate_sm_subscription(ctx):
    if (
        ctx.precondition(
            request_supported,
            on_fail=RunStatus.FAILED,
            on_unknown=RunStatus.UNRESOLVED,
            requestType=ctx.input.requestType,
            requestedPduSessionType=ctx.input.requestedPduSessionType,
            requestedSscMode=ctx.input.requestedSscMode,
        )
        is not Verdict.PASS
    ):
        return None

    return _operation(
        ctx,
        SUBSCRIPTION,
        subscription_validated,
        "sc.subscription-validated",
        failure_routes=VALIDATE_SUBSCRIPTION_ROUTES,
        on_fail=RunStatus.SAFE_STOPPED,
        on_unknown=RunStatus.UNRESOLVED,
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=_s_nssai(ctx.input),
    )


@node
def skip_secondary_authentication(ctx):
    return _operation(
        ctx,
        SECONDARY_AUTH,
        secondary_auth_skipped,
        "saa.secondary-auth-disposition",
        failure_routes=SECONDARY_AUTH_ROUTES,
        on_fail=RunStatus.FAILED,
        on_unknown=RunStatus.UNRESOLVED,
        ue_identity=ctx.subject.supi,
        required="0",
    )


@node
def create_sm_context(ctx, subscription):
    return _operation(
        ctx,
        CREATE_CONTEXT,
        context_created,
        "sc.context-created",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=_s_nssai(ctx.input),
        subSummary=subscription.output["sub_summary"],
    )


@node
def register_uecm(ctx, context):
    return _operation(
        ctx,
        REGISTER_UECM,
        uecm_registered,
        "sc.uecm-registered",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        sessionKeys=context.output["session_keys"],
    )


@node
def establish_sm_policy_association(ctx, context):
    return _operation(
        ctx,
        CREATE_POLICY,
        policy_association_created,
        "pa.policy-association-created",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=_s_nssai(ctx.input),
        pduSessionType=ctx.input.requestedPduSessionType,
        sessionKeys=context.output["session_keys"],
    )


@node
def select_upf_anchor(ctx):
    return _operation(
        ctx,
        DECIDE_ANCHOR,
        anchor_selected,
        "ups.anchor-selected",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=_s_nssai(ctx.input),
    )


@node
def allocate_pdu_session_address(ctx, anchor):
    return _operation(
        ctx,
        ALLOCATE_ADDRESS,
        address_allocated,
        "iam.address-allocated",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        allocator="LOCAL_POOL",
        upAnchorReady=anchor.output["up_anchor"],
    )


@node
def modify_sm_policy_association(ctx, context, policy, address):
    return _operation(
        ctx,
        UPDATE_POLICY,
        policy_updated,
        "pa.policy-updated",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=_s_nssai(ctx.input),
        pduSessionType=ctx.input.requestedPduSessionType,
        sessionKeys=context.output["session_keys"],
        ueAddrAllocated=address.output["ue_addr"],
        policyAssociationId=policy.output["policy_assoc_id"],
    )


@node
def execute_charging_step(ctx):
    return _operation(
        ctx,
        CREATE_CHARGING,
        charging_step_completed,
        "ca.charging-step-skipped",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        ratingGroupRefs="default",
    )


@node
def establish_n4_session(ctx, context, policy, anchor, address):
    return _operation(
        ctx,
        CREATE_UP_SESSION,
        n4_session_established,
        "upn.n4-session-established",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        upIntent=policy.output["up_intent"],
        upAnchorReady=anchor.output["up_anchor"],
        ueAddrAllocated=address.output["ue_addr"],
        dnn=ctx.input.dnn,
        sNssai=_s_nssai(ctx.input),
        pduSessionType=ctx.input.requestedPduSessionType,
    )


@node
def signal_ue_and_access_network(ctx, context, address, n4):
    return _operation(
        ctx,
        SIGNAL_UE_AN,
        access_network_ready,
        "ssm.access-network-ready",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        sessionKeys=context.output["session_keys"],
        ueAddrAllocated=address.output["ue_addr"],
        n4Seid=n4.output["n4_seid"],
    )


@node
def modify_n4_session(ctx, signal, n4):
    return _operation(
        ctx,
        MODIFY_UP_SESSION,
        n3_synchronized,
        "upn.n3-synchronized",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        anTunnelTeid=signal.output["an_tunnel_teid"],
        anTunnelIp=signal.output["an_tunnel_ip"],
        n4Seid=n4.output["n4_seid"],
    )


@node
def record_session_establishment_event(ctx, context):
    return _operation(
        ctx,
        EMIT_EVENTS,
        establishment_event_recorded,
        "se.establishment-event-recorded",
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        event="ESTABLISHED",
        sessionKeys=context.output["session_keys"],
    )


@node
def verify_pdu_session_establishment(ctx, results):
    for predicate, result, guarantee in results:
        if (
            ctx.postcondition(
                predicate,
                evidence={"result": (result, guarantee)},
                goal=True,
                on_fail=RunStatus.SAFE_STOPPED,
                on_unknown=RunStatus.UNRESOLVED,
            )
            is not Verdict.PASS
        ):
            return ctx.stop()
    return ctx.succeed()


@procedure
def main(ctx):
    subscription = validate_sm_subscription(ctx)
    if subscription is None:
        return ctx.stop()
    secondary = skip_secondary_authentication(ctx)
    if secondary is None:
        return ctx.stop()
    context = create_sm_context(ctx, subscription)
    if context is None:
        return ctx.stop()
    registered = register_uecm(ctx, context)
    if registered is None:
        return ctx.stop()
    policy = establish_sm_policy_association(ctx, context)
    if policy is None:
        return ctx.stop()
    anchor = select_upf_anchor(ctx)
    if anchor is None:
        return ctx.stop()
    address = allocate_pdu_session_address(ctx, anchor)
    if address is None:
        return ctx.stop()
    updated_policy = modify_sm_policy_association(ctx, context, policy, address)
    if updated_policy is None:
        return ctx.stop()
    charging = execute_charging_step(ctx)
    if charging is None:
        return ctx.stop()
    n4 = establish_n4_session(ctx, context, updated_policy, anchor, address)
    if n4 is None:
        return ctx.stop()
    access = signal_ue_and_access_network(ctx, context, address, n4)
    if access is None:
        return ctx.stop()
    n3 = modify_n4_session(ctx, access, n4)
    if n3 is None:
        return ctx.stop()
    event = record_session_establishment_event(ctx, context)
    if event is None:
        return ctx.stop()

    results = (
        (subscription_validated, subscription, "sc.subscription-validated"),
        (secondary_auth_skipped, secondary, "saa.secondary-auth-disposition"),
        (context_created, context, "sc.context-created"),
        (uecm_registered, registered, "sc.uecm-registered"),
        (policy_association_created, policy, "pa.policy-association-created"),
        (anchor_selected, anchor, "ups.anchor-selected"),
        (address_allocated, address, "iam.address-allocated"),
        (policy_updated, updated_policy, "pa.policy-updated"),
        (charging_step_completed, charging, "ca.charging-step-skipped"),
        (n4_session_established, n4, "upn.n4-session-established"),
        (access_network_ready, access, "ssm.access-network-ready"),
        (n3_synchronized, n3, "upn.n3-synchronized"),
        (establishment_event_recorded, event, "se.establishment-event-recorded"),
    )
    return verify_pdu_session_establishment(ctx, results)
