"""Python-native syntax migration of the CA-SL v1alpha5 Modify Procedure.

This is intentionally a non-executable design experiment. The Runtime package
and canonical MAS Capability exports are not implemented/published yet. Known
API gaps fail closed instead of fabricating a successful Run.
"""

from collections.abc import Mapping
from typing import Any

from ca_runtime import ExecutionOutcome, Verdict, check, node, procedure


TARGET_FIELDS = (
    "qfi",
    "five_qi",
    "gfbr_ul",
    "gfbr_dl",
    "mfbr_ul",
    "mfbr_dl",
)

ENTRY_KINDS = {
    "UE_INITIATED",
    "AMF_INITIATED",
    "NETWORK_TRIGGERED",
}

# These names must resolve to canonical immutable Capability objects exported
# by the installed MAS Provider package. No such published import is pinned by
# this source snapshot; do not replace them with strings or locally-made objects.
# PARSE_N1_MODIFY = <canonical Provider export>
# MODIFY_QOS_DELTA = <canonical Provider export>


@check
def modify_request_admitted(
    *,
    supi: str,
    pdu_session_id: int,
    entry_kind: str,
    n1_sm: str,
) -> Verdict:
    """Translate modify.request.admitted without trusting caller-supplied SUPI."""
    if not supi or not n1_sm:
        return Verdict.FAIL
    if not 1 <= pdu_session_id <= 15:
        return Verdict.FAIL
    if entry_kind not in ENTRY_KINDS:
        return Verdict.FAIL
    return Verdict.PASS


@check
def n1_modify_parsed(result: Mapping[str, str]) -> Verdict:
    """Translate modify.mas.n1_parsed over the Owner's decoded N1 output."""
    if result.get("requested_kind") != "qos_flow_descriptions":
        return Verdict.FAIL
    if any(not result.get(field) for field in TARGET_FIELDS):
        return Verdict.FAIL
    return Verdict.PASS


@check
def qos_delta_applied(
    applied: Mapping[str, str],
    parsed: Mapping[str, str],
) -> Verdict:
    """Translate modify.mas.qos_delta_applied with exact string equality.

    This two-input check preserves the source predicate. The current
    ctx.postcondition API accepts one latest Observation only, so there is not
    yet a valid stage call for this check. See the migration record.
    """
    state = applied.get("qos_delta_state")

    if state == "APPLIED":
        if applied.get("n1n2_dispatched") != "1":
            return Verdict.FAIL
    elif state == "ALREADY":
        # The source contract requires the field to be absent, not merely false.
        if "n1n2_dispatched" in applied:
            return Verdict.FAIL
    else:
        # Includes PFCP_APPLIED_N1N2_FAILED and every unrecognized state.
        return Verdict.FAIL

    for field in TARGET_FIELDS:
        if field not in applied or field not in parsed:
            return Verdict.FAIL
        # Deliberately no int(), float(), stripping, or numeric normalization.
        if applied[field] != parsed[field]:
            return Verdict.FAIL

    return Verdict.PASS


def _host_trusted_supi(_ctx: Any) -> str:
    """Placeholder for a Host-owned subject accessor; not defined by the ADR."""
    raise NotImplementedError(
        "Trusted SUPI access is not exposed by the current ExecutionContext design"
    )


@node
def validate_modify_request(ctx: Any) -> ExecutionOutcome | None:
    request = ctx.input
    verdict = ctx.precondition(
        modify_request_admitted,
        supi=_host_trusted_supi(ctx),
        pdu_session_id=request.pduSessionId,
        entry_kind=request.entryKind,
        n1_sm=request.n1Sm,
    )
    if verdict is not Verdict.PASS:
        return ctx.stop()
    return None


@node
def parse_n1(ctx: Any) -> Mapping[str, str] | ExecutionOutcome:
    request = ctx.input
    observed = ctx.observe(
        PARSE_N1_MODIFY,
        ue_identity=_host_trusted_supi(ctx),
        psi=request.pduSessionId,
        parse_n1="1",
        n1_sm=request.n1Sm,
    )
    if observed.outcome.status != "OK":
        return ctx.stop()

    if (
        ctx.postcondition(n1_modify_parsed, observation=observed)
        is not Verdict.PASS
    ):
        return ctx.stop()

    return observed.output


@node
def apply_qos_delta(
    ctx: Any,
    parsed: Mapping[str, str],
) -> ExecutionOutcome:
    request = ctx.input
    applied = ctx.operation(
        MODIFY_QOS_DELTA,
        ue_identity=_host_trusted_supi(ctx),
        psi=request.pduSessionId,
        qos_flows_delta="1",
        qfi=parsed["qfi"],
        five_qi=parsed["five_qi"],
        gfbr_ul=parsed["gfbr_ul"],
        gfbr_dl=parsed["gfbr_dl"],
        mfbr_ul=parsed["mfbr_ul"],
        mfbr_dl=parsed["mfbr_dl"],
    )
    if applied.outcome.status != "OK":
        return ctx.stop()

    return verify_modify_completion(ctx, parsed, applied.output)


@node
def verify_modify_completion(
    ctx: Any,
    parsed: Mapping[str, str],
    applied: Mapping[str, str],
) -> ExecutionOutcome:
    # The source goal compares a Mutation result with the earlier parse result.
    # The current Runtime only permits postcondition(check, observation=latest
    # successful Observation) after the last Operation. It has no supported
    # API for this two-source goal check and the Skill declares no independent
    # post-Mutation read Capability. Do not pass applied as an Observation.
    _ = qos_delta_applied, parsed, applied
    return ctx.unknown(
        "DESIGN_GAP: postcondition cannot compare the applied Operation result "
        "with the earlier parsed Observation"
    )


@procedure
def main(ctx: Any) -> ExecutionOutcome:
    validation = validate_modify_request(ctx)
    if isinstance(validation, ExecutionOutcome):
        return validation

    parsed = parse_n1(ctx)
    if isinstance(parsed, ExecutionOutcome):
        return parsed

    return apply_qos_delta(ctx, parsed)
