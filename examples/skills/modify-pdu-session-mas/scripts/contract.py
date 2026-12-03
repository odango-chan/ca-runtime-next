"""Host-bound contract for the Scheme C MAS Modify Skill."""

from dataclasses import dataclass
from collections.abc import Mapping

from ca_runtime import Capability, SkillContract

OWNER_ID = "openamsm.smf.mas"
MAX_ACTIONS = 16

CAPABILITY_SPECS = (
    ("mas.ssm.n1.modify.parse", "SSM.PARSE_N1_MODIFY", False),
    ("mas.upn.up.qos.delta", "UPN.MODIFY_QOS_DELTA", True),
)


@dataclass(frozen=True)
class ModifyRequest:
    pduSessionId: int
    entryKind: str


def build_contract(
    event_type: str,
    canonical_capabilities: Mapping[str, Capability],
    goal_checks: tuple,
) -> SkillContract:
    """Bind only the two published Scheme C Owner capabilities.

    The Host validates the JSON Schema, classifies entryKind, retains the exact
    original N1 in private context and constructs ModifyRequest. Raw N1 bytes
    are deliberately absent from this Skill-facing request.
    """
    if not isinstance(event_type, str) or not event_type.strip():
        raise ValueError("a Host-defined event_type is required")
    if set(canonical_capabilities) != {
        capability_id for capability_id, _, _ in CAPABILITY_SPECS
    }:
        raise ValueError("the canonical MAS Capability set is incomplete or excessive")

    ordered = []
    for capability_id, callable_id, mutation in CAPABILITY_SPECS:
        capability = canonical_capabilities[capability_id]
        if (
            type(capability) is not Capability
            or capability.owner_id != OWNER_ID
            or capability.capability_id != capability_id
            or capability.callable_id != callable_id
            or capability.mutation is not mutation
        ):
            raise ValueError(f"noncanonical MAS Capability binding: {capability_id}")

        ordered.append(capability)

    return SkillContract(
        event_type=event_type,
        request_schema=ModifyRequest,
        capabilities=tuple(ordered),
        goal_checks=tuple(goal_checks),
        max_actions=MAX_ACTIONS,
    )
