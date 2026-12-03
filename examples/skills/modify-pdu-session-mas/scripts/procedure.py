"""Python Procedure port of the two-occurrence Scheme C MAS Modify Skill."""

from collections.abc import Mapping

from ca_runtime import CallStatus, RunStatus, Verdict, check, node, procedure

PARSE_N1 = "mas.ssm.n1.modify.parse"
MODIFY_QOS_DELTA = "mas.upn.up.qos.delta"

TARGET_FIELDS = (
    "qfi",
    "five_qi",
    "gfbr_ul",
    "gfbr_dl",
    "mfbr_ul",
    "mfbr_dl",
)


@check
def modify_request_admitted(supi, pduSessionId, entryKind):
    return (
        Verdict.PASS
        if supi != ""
        and 1 <= pduSessionId <= 15
        and entryKind
        in ("UE_INITIATED", "AMF_INITIATED", "NETWORK_TRIGGERED")
        else Verdict.FAIL
    )


@check
def n1_modify_parsed(result):
    if not isinstance(result, Mapping):
        return Verdict.FAIL
    return (
        Verdict.PASS
        if result.get("qfi") not in (None, "")
        and result.get("requested_kind") == "qos_flow_descriptions"
        and all(result.get(field) not in (None, "") for field in TARGET_FIELDS[1:])
        else Verdict.FAIL
    )


@check
def qos_delta_applied(result, parsed):
    if not isinstance(result, Mapping) or not isinstance(parsed, Mapping):
        return Verdict.FAIL

    state = result.get("qos_delta_state")
    applied = state == "APPLIED" and result.get("n1n2_dispatched") == "1"
    already = state == "ALREADY" and "n1n2_dispatched" not in result
    target_matches = all(
        isinstance(result.get(field), str)
        and result.get(field) != ""
        and result.get(field) == parsed.get(field)
        for field in TARGET_FIELDS
    )
    return Verdict.PASS if (applied or already) and target_matches else Verdict.FAIL


GOAL_CHECKS = (n1_modify_parsed, qos_delta_applied)


@node
def validate_modify_request(ctx):
    return ctx.precondition(
        modify_request_admitted,
        supi=ctx.subject.supi,
        pduSessionId=ctx.input.pduSessionId,
        entryKind=ctx.input.entryKind,
    )


@node
def parse_n1(ctx):
    # The Host/typed Provider supplies the exact retained 0xc9 N1 from private
    # Invocation context. It is never a Skill request field or argument.
    result = ctx.observe(
        ctx.capability(PARSE_N1),
        failure_routes={
            "FAILED": RunStatus.FAILED,
            "DENIED": RunStatus.FAILED,
        },
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        parse_n1="1",
    )
    if result.status is not CallStatus.OK:
        return None
    if (
        ctx.postcondition(
            n1_modify_parsed,
            evidence={"result": (result, "ssm.n1-modify-parsed")},
            goal=False,
            on_fail=RunStatus.SAFE_STOPPED,
            on_unknown=RunStatus.SAFE_STOPPED,
        )
        is not Verdict.PASS
    ):
        return None
    return result


@node
def apply_qos_delta(ctx, parsed):
    result = ctx.operation(
        ctx.capability(MODIFY_QOS_DELTA),
        failure_routes={
            "NOT_COMMITTED": RunStatus.FAILED,
            "FAILED": RunStatus.FAILED,
            "DENIED": RunStatus.FAILED,
            "OUTCOME_UNKNOWN": RunStatus.SAFE_STOPPED,
        },
        ue_identity=ctx.subject.supi,
        psi=ctx.input.pduSessionId,
        qos_flows_delta="1",
        qfi=parsed.output["qfi"],
        five_qi=parsed.output["five_qi"],
        gfbr_ul=parsed.output["gfbr_ul"],
        gfbr_dl=parsed.output["gfbr_dl"],
        mfbr_ul=parsed.output["mfbr_ul"],
        mfbr_dl=parsed.output["mfbr_dl"],
    )
    if result.status is not CallStatus.OK:
        return None
    if (
        ctx.postcondition(
            qos_delta_applied,
            evidence={
                "result": (result, "upn.qos-delta-applied"),
                "parsed": (parsed, "ssm.n1-modify-parsed"),
            },
            goal=False,
            on_fail=RunStatus.SAFE_STOPPED,
            on_unknown=RunStatus.SAFE_STOPPED,
        )
        is not Verdict.PASS
    ):
        return None
    return result


@node
def verify_modify_completion(ctx, parsed, applied):
    if (
        ctx.postcondition(
            n1_modify_parsed,
            evidence={"result": (parsed, "ssm.n1-modify-parsed")},
            goal=True,
            on_fail=RunStatus.SAFE_STOPPED,
            on_unknown=RunStatus.SAFE_STOPPED,
        )
        is not Verdict.PASS
    ):
        return ctx.stop()

    if (
        ctx.postcondition(
            qos_delta_applied,
            evidence={
                "result": (applied, "upn.qos-delta-applied"),
                "parsed": (parsed, "ssm.n1-modify-parsed"),
            },
            goal=True,
            on_fail=RunStatus.SAFE_STOPPED,
            on_unknown=RunStatus.SAFE_STOPPED,
        )
        is not Verdict.PASS
    ):
        return ctx.stop()

    return ctx.succeed()


@procedure
def main(ctx):
    if validate_modify_request(ctx) is not Verdict.PASS:
        return ctx.stop()

    parsed = parse_n1(ctx)
    if parsed is None:
        return ctx.stop()

    applied = apply_qos_delta(ctx, parsed)
    if applied is None:
        return ctx.stop()

    return verify_modify_completion(ctx, parsed, applied)
