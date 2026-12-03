"""Host-bound contract for the MAS initial PDU Session Skill."""

from collections.abc import Mapping
from dataclasses import dataclass

from ca_runtime import Capability, SkillContract

OWNER_ID = "openamsm.smf.mas"
MAX_ACTIONS = 32

# Stable Capability ID -> published Owner Callable ID / effect.
CAPABILITY_SPECS = (
    ("mas.sc.subscription.validate", "SC.VALIDATE_SUBSCRIPTION", True),
    ("mas.saa.secondary.auth", "SAA.SECONDARY_AUTH", True),
    ("mas.sc.context.create", "SC.CREATE_SM_CONTEXT", True),
    ("mas.sc.uecm.register", "SC.REGISTER_UECM", True),
    ("mas.pa.sm.policy.create", "PA.CREATE_SM_POLICY", True),
    ("mas.ups.anchor.decide", "UPS.DECIDE_ANCHOR", True),
    ("mas.iam.address.allocate", "IAM.ALLOCATE_ADDRESS", True),
    ("mas.pa.sm.policy.update", "PA.UPDATE_SM_POLICY", True),
    ("mas.ca.charging.create", "CA.CREATE_CHARGING", True),
    ("mas.upn.up.session.create", "UPN.CREATE_UP_SESSION", True),
    ("mas.ssm.ue.an.signal", "SSM.SIGNAL_UE_AN", True),
    ("mas.upn.up.session.modify", "UPN.MODIFY_UP_SESSION", True),
    ("mas.se.events.emit", "SE.EMIT_EVENTS", True),
)


@dataclass(frozen=True)
class SNssai:
    sst: int
    sd: str | None = None


@dataclass(frozen=True)
class ServingPlmn:
    mcc: str
    mnc: str


@dataclass(frozen=True)
class EstablishmentRequest:
    pduSessionId: int
    pti: int
    requestType: int
    dnn: str
    sNssai: SNssai
    servingPlmn: ServingPlmn
    requestedPduSessionType: str
    requestedSscMode: int


def build_contract(
    event_type: str,
    canonical_capabilities: Mapping[str, Capability],
    goal_checks: tuple,
) -> SkillContract:
    """Bind the Skill to Host-supplied canonical Owner Capability objects.

    The Host validates the JSON request against the adjacent JSON Schema and
    converts it to EstablishmentRequest before constructing the Invocation.
    This module never manufactures Capability identities.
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
        request_schema=EstablishmentRequest,
        capabilities=tuple(ordered),
        goal_checks=tuple(goal_checks),
        max_actions=MAX_ACTIONS,
    )
