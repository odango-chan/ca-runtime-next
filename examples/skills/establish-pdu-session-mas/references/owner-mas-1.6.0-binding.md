# OpenAMSM MAS Owner 1.6.0 binding

## Pinned package identity

| Item | Value |
|---|---|
| Owner | `openamsm.smf.mas` |
| Package ID | `urn:openamsm:mas:tool-contracts` |
| Package version | `1.6.0` |
| ToolCatalog | `connectionagent.io/toolcatalog/2` |
| CapabilityContracts | `connectionagent.io/capability-contracts/2` |
| Schema namespace | `urn:openamsm:mas:v2:` |
| Publication digest | `sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` |
| Owner publication | [env-openamsm PR #33](https://github.com/odango-chan/env-openamsm/pull/33) |
| Package design/acceptance boundary | [Owner 1.6.0 contract](https://github.com/odango-chan/env-openamsm/blob/main/docs/owner-mas-1.6.0-contract.md) |

The package contains 22 public Capability IDs with 22 unique Callables. Its
ToolCatalog has 23 operation contracts because `MAS.RECONCILE` is internal-only.
This Skill binds only the following 13 public MUTATION Capabilities. Every
mutation must return a matching Receipt/Commit Proof for the original
Invocation, and every step must provide its declared Evidence Guarantee.

## Exact operation mapping

| # | Python Node | Capability ID | Owner Callable | Evidence Guarantee |
|---:|---|---|---|---|
| 1 | `validate_sm_subscription` | `mas.sc.subscription.validate` | `SC.VALIDATE_SUBSCRIPTION` | `sc.subscription-validated` |
| 2 | `skip_secondary_authentication` | `mas.saa.secondary.auth` | `SAA.SECONDARY_AUTH` | `saa.secondary-auth-disposition` |
| 3 | `create_sm_context` | `mas.sc.context.create` | `SC.CREATE_SM_CONTEXT` | `sc.context-created` |
| 4 | `register_uecm` | `mas.sc.uecm.register` | `SC.REGISTER_UECM` | `sc.uecm-registered` |
| 5 | `create_sm_policy` | `mas.pa.sm.policy.create` | `PA.CREATE_SM_POLICY` | `pa.policy-association-created` |
| 6 | `decide_upf_anchor` | `mas.ups.anchor.decide` | `UPS.DECIDE_ANCHOR` | `ups.anchor-selected` |
| 7 | `allocate_ue_address` | `mas.iam.address.allocate` | `IAM.ALLOCATE_ADDRESS` | `iam.address-allocated` |
| 8 | `update_sm_policy` | `mas.pa.sm.policy.update` | `PA.UPDATE_SM_POLICY` | `pa.policy-updated` |
| 9 | `complete_charging_step` | `mas.ca.charging.create` | `CA.CREATE_CHARGING` | `ca.charging-step-skipped` |
| 10 | `create_n4_session` | `mas.upn.up.session.create` | `UPN.CREATE_UP_SESSION` | `upn.n4-session-established` |
| 11 | `signal_ue_and_an` | `mas.ssm.ue.an.signal` | `SSM.SIGNAL_UE_AN` | `ssm.access-network-ready` |
| 12 | `synchronize_n3` | `mas.upn.up.session.modify` | `UPN.MODIFY_UP_SESSION` | `upn.n3-synchronized` |
| 13 | `record_establishment_event` | `mas.se.establishment-event.record` | `SE.EMIT_EVENTS` | `se.establishment-event-recorded` |

## Published argument and output shapes

| Callable | Required arguments | Required output fields |
|---|---|---|
| `SC.VALIDATE_SUBSCRIPTION` | `ue_identity, psi, dnn, sNssai` | `validated="1", sub_summary` |
| `SAA.SECONDARY_AUTH` | `ue_identity, required="0"` | `phase="SKIPPED"` |
| `SC.CREATE_SM_CONTEXT` | `ue_identity, psi, dnn, sNssai, subSummary` | `session_keys, lifecycle="OPERATIONAL"` |
| `SC.REGISTER_UECM` | `ue_identity, psi, sessionKeys` | `uecm_registered="1"` |
| `PA.CREATE_SM_POLICY` | `ue_identity, psi, dnn, sNssai, pduSessionType="IPV4", sessionKeys` | `up_intent, authorized_qos, policy_assoc_id` |
| `UPS.DECIDE_ANCHOR` | `ue_identity, psi, dnn, sNssai` | `up_anchor="1"` |
| `IAM.ALLOCATE_ADDRESS` | `ue_identity, psi, dnn, allocator="LOCAL_POOL", upAnchorReady` | `ue_addr="1"` |
| `PA.UPDATE_SM_POLICY` | `ue_identity, psi, dnn, sNssai, pduSessionType="IPV4", sessionKeys, ueAddrAllocated, policyAssociationId` | `up_intent, authorized_qos, policy_assoc_id` |
| `CA.CREATE_CHARGING` | `ue_identity, psi, ratingGroupRefs="default"` | `charging_ref="1"` |
| `UPN.CREATE_UP_SESSION` | `ue_identity, psi, upIntent, upAnchorReady, ueAddrAllocated, dnn, sNssai, pduSessionType="IPV4"` | `n4_seid, est_done="1"` |
| `SSM.SIGNAL_UE_AN` | `ue_identity, psi, sessionKeys, ueAddrAllocated, n4Seid` | `an_tunnel="1", an_tunnel_teid, an_tunnel_ip` |
| `UPN.MODIFY_UP_SESSION` | `ue_identity, psi, anTunnelTeid, anTunnelIp, n4Seid` | `n3_synced="1"` |
| `SE.EMIT_EVENTS` | `ue_identity, psi, event="ESTABLISHED", sessionKeys` | `last_event="1"` |

Optional outputs such as `sm_context_ref`, `ran_teid`, and returned `n4_seid`
from the Modify step are not treated as required by this Skill.

## Binding rules

- `contract.py` receives canonical Capability objects from the trusted Host
  registry; it does not instantiate or clone Capability objects.
- The binder checks Owner ID, Capability ID, Callable ID, and MUTATION Effect.
  Runtime checks object identity against the installed canonical objects.
- `ctx.capability(id)` resolves only one Capability already present in this
  SkillContract. It is not a global Catalog lookup.
- Owner output schemas and Host-side validation remain authoritative. The
  Python checks below are business gates, not replacements for Owner schemas.
- `MAS.RECONCILE` remains internal-only and is not declared by this Skill.
