"""Bind this Skill to canonical exports from the installed MAS Owner package.

This module creates no Capability objects. The trusted Host supplies the
canonical registry and the Host-owned typed request class at bind time.
"""

from collections.abc import Mapping

from ca_runtime import Capability, SkillContract

from .procedure import establishment_goal
from .when import EVENT_TYPE

OWNER_ID = "openamsm.smf.mas"
OWNER_PACKAGE_ID = "urn:openamsm:mas:tool-contracts"
OWNER_PACKAGE_VERSION = "1.6.0"
OWNER_PUBLICATION_DIGEST = (
    "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b"
)
MAX_ACTIONS = 32

# Skill-facing Capability ID -> the one public Owner Callable in package 1.6.0.
# The Skill never constructs a Capability or chooses a backend operation.
CAPABILITY_BINDINGS = (
    ("mas.sc.subscription.validate", "SC.VALIDATE_SUBSCRIPTION"),
    ("mas.saa.secondary.auth", "SAA.SECONDARY_AUTH"),
    ("mas.sc.context.create", "SC.CREATE_SM_CONTEXT"),
    ("mas.sc.uecm.register", "SC.REGISTER_UECM"),
    ("mas.pa.sm.policy.create", "PA.CREATE_SM_POLICY"),
    ("mas.ups.anchor.decide", "UPS.DECIDE_ANCHOR"),
    ("mas.iam.address.allocate", "IAM.ALLOCATE_ADDRESS"),
    ("mas.pa.sm.policy.update", "PA.UPDATE_SM_POLICY"),
    ("mas.ca.charging.create", "CA.CREATE_CHARGING"),
    ("mas.upn.up.session.create", "UPN.CREATE_UP_SESSION"),
    ("mas.ssm.ue.an.signal", "SSM.SIGNAL_UE_AN"),
    ("mas.upn.up.session.modify", "UPN.MODIFY_UP_SESSION"),
    ("mas.se.establishment-event.record", "SE.EMIT_EVENTS"),
)


def bind_contract(
    capabilities: Mapping[str, Capability], request_schema: type
) -> SkillContract:
    """Build the SkillContract from trusted, already-installed Owner exports."""
    if not isinstance(request_schema, type):
        raise ValueError("BINDING_ERROR: Host request schema must be a type")

    missing = [
        capability_id
        for capability_id, _ in CAPABILITY_BINDINGS
        if capability_id not in capabilities
    ]
    if missing:
        raise ValueError(f"BINDING_ERROR: missing Capability exports: {missing}")

    bound: list[Capability] = []
    for capability_id, callable_id in CAPABILITY_BINDINGS:
        capability = capabilities[capability_id]
        if not isinstance(capability, Capability):
            raise ValueError(
                f"BINDING_ERROR: invalid Capability export: {capability_id}"
            )
        if (
            capability.owner_id != OWNER_ID
            or capability.capability_id != capability_id
            or capability.callable_id != callable_id
            or capability.mutation is not True
        ):
            raise ValueError(
                f"BINDING_ERROR: Owner 1.6.0 binding mismatch: {capability_id}"
            )
        bound.append(capability)

    if len({id(capability) for capability in bound}) != len(bound):
        raise ValueError("BINDING_ERROR: one Capability object cannot satisfy two IDs")

    return SkillContract(
        event_type=EVENT_TYPE,
        request_schema=request_schema,
        capabilities=tuple(bound),
        goal_checks=(establishment_goal,),
    )
