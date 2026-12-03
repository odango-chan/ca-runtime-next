---
name: establish-pdu-session-mas
description: Python Runtime port of the OpenAMSM MAS policy-first initial PDU Session establishment Skill.
---

# Establish PDU Session — OpenAMSM MAS policy-first profile

**Migration status: Python Procedure implemented; Host/Provider binding and live Python E2E NOT_RUN; production NOT_QUALIFIED.**

This package ports the real 13-occurrence MAS Create Procedure. It does not replace the conventional 3GPP-first `establish-pdu-session` Skill and does not run after a separate successful Session creation.

## Source and contract provenance

- **Python port source snapshot:** `odango-chan/ca-skills@8f5679afe4bc434333ec6e028f7bf7f06b199c1b` (Owner-linked main snapshot).
- **Historical Development E2E source:** `odango-chan/ca-skills@494b05f`, PR #84; this is the source used by the 2026-11-23 run, not the exact source snapshot ported here.
- Published Owner package: `urn:openamsm:mas:tool-contracts` v1alpha4; Owner identity: `openamsm.smf.mas`.
- Between the E2E pin and the port snapshot, the public package identity and Predicate Schema IDs were relinked to Owner v1alpha4, and explicit `NOT_COMMITTED` routes were added to the Operation nodes. The request Schemas are byte-identical; the Create/Modify business node order, arguments and Predicate expressions are otherwise unchanged.
- `ca-skills` PR #85 statically verified the Owner-linked source with released `skillc v2.0.2`; that is static Compiler evidence only, not a live E2E of this Python port.
- Historical real Development E2E: [Scheme C final Create → Modify → Release](https://github.com/odango-chan/ca-agent-demo/tree/main/artifacts/reviews/20261123-scheme-c-final).

The historical Create run completed 13 Owner occurrences. Its evidence does not qualify this Python port or establish Production Admission. The original run had `commit_proof=ABSENT` for MAS mutations; the published Owner v1alpha4 receipt/commit contract must be verified by the actual Host/Provider integration.

## Goal and business invariants

**Goal:** `pdu_session.initial_request_fulfilled`.

### Admission and identity

- This Skill handles only an authenticated, admitted initial UE-requested `CreateSMContext` occurrence for the fixed IPv4 / SSC1 / local-pool profile.
- The Host owns ingress authentication, exact SUPI / PSI / lifecycle correlation, duplicate suppression and the original Invocation identity. SUPI is supplied through trusted `Invocation.subject`; it is never inferred from the request body.
- Do not add a second AMF-registration query or a `CM CONNECTED` gate. The first `SC.VALIDATE_SUBSCRIPTION` call may materialize an SMF session shell, so shell presence or a separate session-absence check is not proof that establishment already succeeded.

### Policy-first ordering and profile limits

- Preserve the source order: subscription validation → fixed secondary-auth disposition → SM Context → UECM registration → initial PCF policy → UPF anchor decision → address allocation → update the same policy association → charging step → N4 establishment → UE / access-network signaling → N4 modification → local event marker.
- Initial policy creation precedes anchor selection and address allocation. The later policy update must remain bound to the same association and the same session occurrence; the Owner resolves the actual allocated address internally.
- `SAA.SECONDARY_AUTH` is deliberately fixed to `required="0"`. Auth-required profiles are outside this Skill's scope and must not be silently accepted.
- `SC.REGISTER_UECM` occurs before PCF / N4 in this MAS plan. This is a deliberate MAS ordering deviation, not a claim that the sequence is the normative 3GPP procedure.
- `allocator="LOCAL_POOL"` is fixed. The optional `IAM.CONFIRM_ADDRESS` path is not part of this profile.

### Owner output meanings

- `up_anchor` and `ue_addr` are `"1"` / `"0"` readiness or allocation markers, not a UPF identity or the UE's actual IP address. Do not treat either marker as a resource identifier or substitute it for the actual address.
- `n4_seid` is the single UPF SEID exposed by this Owner path; it is not an SMF / UPF SEID pair.
- The source contract does not define `stateRef`; do not invent one or derive private resource identities from these marker fields.
- `CA.CREATE_CHARGING` currently completes a source-plan step with `charging_ref="1"` / `NOT_IMPL_skip`; it does not prove that a charging reservation exists. `SE.EMIT_EVENTS` records a local MAS event, not a 3GPP SM Context Status Notify.

### Host continuation and resource responsibility

- `SSM.SIGNAL_UE_AN` may remain pending for the access-network result. The Host correlates the later `UpdateSMContext` result to that exact pending Owner occurrence and resumes the same Run; it must not create a second Skill Invocation or start a competing workflow.
- The Host also owns the paired step-17 service response, resource responsibility, late-result handling and exact-original mutation reconciliation. The Skill does not add a separate Wait / Poll node or an authored compensation-and-replan path.
- After a mutation may have been submitted, preserve its original Receipt and let the Host / Owner reconcile that exact mutation. Never infer `NOT_COMMITTED` from a timeout and never automatically retry or replan an uncertain mutation.

## Runtime binding

The Host must:

1. Validate the request against `schemas/establishment-request.schema.yaml`.
2. Convert it to the frozen `EstablishmentRequest` dataclass from `scripts/contract.py`.
3. Supply the trusted SUPI in `Invocation.subject`.
4. Supply the Host action budget and the canonical v1alpha4 Capability objects.
5. Supply its own event type to `build_contract`; this repository does not guess or invent an Nsmf event-type string.

Example binding:

~~~python
contract = build_contract(
    event_type=host_event_type,
    canonical_capabilities=owner_capabilities,
    goal_checks=GOAL_CHECKS,
)
~~~

The Runtime currently executes an already-selected Procedure. Resolver / `when.py` integration is not implemented here, so this package does not claim to be independently dispatchable yet. The Skill does not create Capability identities; it resolves only the canonical objects declared in its contract through `ctx.capability()`.

## Procedure semantics

The Python Procedure preserves all 13 source occurrences, their argument dependencies and Owner Evidence Guarantees. The fixed profile uses `required="0"` for secondary authentication and `allocator="LOCAL_POOL"`.

The charging step is deliberately named and checked as a step-completion marker. The current Owner output `charging_ref="1"` with `NOT_IMPL_skip` does not prove a charging reservation. Likewise, `SE.EMIT_EVENTS` proves a local MAS event marker, not a 3GPP SM Context Status Notify.

The `SSM.SIGNAL_UE_AN` HostPort call owns its pending callback correlation. A verified N2 Setup Response completes that same Owner occurrence and same Run; it must not start a second Skill Invocation. The Runtime Skill ceiling remains `max_actions=32` for the 13 source Owner occurrences. Host-owned Reconcile READs share the effective Host budget and are accounted by the Host.

See [source mapping](references/source-mapping.md) for the full node-to-Callable and Goal mapping.
