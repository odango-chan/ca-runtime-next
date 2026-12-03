# MAS PDU Session Create — YAML to Python mapping

## Pinned source and evidence

- Python port source snapshot: `odango-chan/ca-skills@8f5679afe4bc434333ec6e028f7bf7f06b199c1b`.
- Historical Development E2E Skill source: `odango-chan/ca-skills@494b05f` (PR #84); historical final report: `ca-agent-demo/artifacts/reviews/20261123-scheme-c-final`.
- Published Owner package: `env-openamsm/contracts/mas/v1alpha4`, Owner `openamsm.smf.mas`.
- The later source snapshot relinks dependency / Predicate Schema identities to Owner v1alpha4 and adds explicit `NOT_COMMITTED` Operation routes. The Create request Schema is unchanged; node order, arguments and Predicate expressions remain aligned with the E2E pin.
- PR #85 statically verified the Owner-linked source with released `skillc v2.0.2`; it did not rerun the historical live E2E or execute this Python port.

## Occurrence mapping

| CA-SL node | Python Node | Capability / Callable | Effect | Goal predicate / guarantee |
|---|---|---|---|---|
| validate-sm-subscription | validate_sm_subscription | mas.sc.subscription.validate / SC.VALIDATE_SUBSCRIPTION | MUTATION | subscription_validated / sc.subscription-validated |
| skip-secondary-authentication | skip_secondary_authentication | mas.saa.secondary.auth / SAA.SECONDARY_AUTH | MUTATION | secondary_auth_skipped / saa.secondary-auth-disposition |
| create-sm-context | create_sm_context | mas.sc.context.create / SC.CREATE_SM_CONTEXT | MUTATION | context_created / sc.context-created |
| register-uecm | register_uecm | mas.sc.uecm.register / SC.REGISTER_UECM | MUTATION | uecm_registered / sc.uecm-registered |
| establish-sm-policy-association | establish_sm_policy_association | mas.pa.sm.policy.create / PA.CREATE_SM_POLICY | MUTATION | policy_association_created / pa.policy-association-created |
| select-upf-anchor | select_upf_anchor | mas.ups.anchor.decide / UPS.DECIDE_ANCHOR | MUTATION | anchor_selected / ups.anchor-selected |
| allocate-pdu-session-address | allocate_pdu_session_address | mas.iam.address.allocate / IAM.ALLOCATE_ADDRESS | MUTATION | address_allocated / iam.address-allocated |
| modify-sm-policy-association | modify_sm_policy_association | mas.pa.sm.policy.update / PA.UPDATE_SM_POLICY | MUTATION | policy_updated / pa.policy-updated |
| execute-charging-step | execute_charging_step | mas.ca.charging.create / CA.CREATE_CHARGING | MUTATION | charging_step_completed / ca.charging-step-skipped |
| establish-n4-session | establish_n4_session | mas.upn.up.session.create / UPN.CREATE_UP_SESSION | MUTATION | n4_session_established / upn.n4-session-established |
| signal-ue-and-access-network | signal_ue_and_access_network | mas.ssm.ue.an.signal / SSM.SIGNAL_UE_AN | MUTATION | access_network_ready / ssm.access-network-ready |
| modify-n4-session | modify_n4_session | mas.upn.up.session.modify / UPN.MODIFY_UP_SESSION | MUTATION | n3_synchronized / upn.n3-synchronized |
| record-session-establishment-event | record_session_establishment_event | mas.se.events.emit / SE.EMIT_EVENTS | MUTATION | establishment_event_recorded / se.establishment-event-recorded |

The Python implementation retains one Host-verified result per source occurrence. Intermediate Checks use `goal=False`; the terminal Node re-evaluates all 13 declared Goal Checks using named evidence bindings from the same Run. This is why the final Postcondition can compare all earlier Owner outputs after the last Operation without inventing a synthetic aggregate Observation.

## Argument and dependency mapping

- `ue_identity` always comes from trusted `ctx.subject.supi`, never the Skill request.
- `psi` comes from `request.pduSessionId`.
- `dnn`, `sNssai` and `requestedPduSessionType` are preserved from the validated request.
- `subSummary` comes from `SC.VALIDATE_SUBSCRIPTION.sub_summary`.
- `sessionKeys` comes from `SC.CREATE_SM_CONTEXT.session_keys`.
- `policyAssociationId` comes from `PA.CREATE_SM_POLICY.policy_assoc_id`.
- `upAnchorReady` comes from `UPS.DECIDE_ANCHOR.up_anchor`.
- `ueAddrAllocated` comes from `IAM.ALLOCATE_ADDRESS.ue_addr`.
- `upIntent` comes from `PA.UPDATE_SM_POLICY.up_intent`.
- `n4Seid` comes from `UPN.CREATE_UP_SESSION.n4_seid`.
- `anTunnelTeid` and `anTunnelIp` come from `SSM.SIGNAL_UE_AN`.

The optional `IAM.CONFIRM_ADDRESS` is omitted because this profile fixes `LOCAL_POOL`. No Skill-authored compensation/replan path is introduced; Host/Owner Reconcile remains the only authority for an uncertain original mutation.

## Semantic limits retained

- `CA.CREATE_CHARGING` currently reports a step marker (`charging_ref="1"`, `NOT_IMPL_skip`); this is not a charging reservation.
- `SE.EMIT_EVENTS` records a local MAS event; it is not proof of 3GPP SM Context Status Notify.
- The `SSM.SIGNAL_UE_AN` pending callback is consumed by the same Host invocation and Run. N2 Setup Response must not create another Skill run.
- Skill action ceiling: 32. The source procedure has 13 Owner occurrences. Host-owned Reconcile READs also consume the effective Host budget.
- Historical Development E2E success is not Production Qualification. The 2026-11-23 run had `commit_proof=ABSENT` on MAS mutations. The Python port's live Owner/Provider execution remains NOT_RUN.
