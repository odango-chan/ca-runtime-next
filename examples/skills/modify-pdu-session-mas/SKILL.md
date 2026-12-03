---
name: modify-pdu-session-mas
description: Python Runtime port of the two-occurrence OpenAMSM Scheme C MAS QoS Modify Skill.
---

# Modify PDU Session — OpenAMSM Scheme C MAS profile

**Migration status: Python Procedure implemented; Host/Provider binding and live Python E2E NOT_RUN; production NOT_QUALIFIED.**

This port preserves the merged Scheme C Owner transaction. It does not use the older OES-shaped `SC.UPDATE_SM_CONTEXT` / `UPN.MODIFY_UP_SESSION_INTENT` / `SSM.SIGNAL_UE_AN_MODIFY` / `UPN.MODIFY_QOS_FLOWS` sequence.

## Source and contract provenance

- **Python port source snapshot:** `odango-chan/ca-skills@8f5679afe4bc434333ec6e028f7bf7f06b199c1b` (Owner-linked main snapshot).
- **Historical Development E2E source:** `odango-chan/ca-skills@494b05f`, PR #84; this is not the exact source snapshot ported here.
- Published Owner package: `urn:openamsm:mas:tool-contracts` v1alpha4; Owner identity: `openamsm.smf.mas`.
- Between the E2E pin and the port snapshot, the dependency and Predicate Schema identities were relinked to Owner v1alpha4 and an explicit `NOT_COMMITTED` route was added to the QoS mutation. The request Schema is byte-identical; the two Operation nodes, argument bindings and Predicate expressions are otherwise unchanged.
- `ca-skills` PR #85 statically verified the Owner-linked source with released `skillc v2.0.2`; that is not a live E2E of this Python port.
- Historical real Development E2E: [Scheme C final Create → Modify → Release](https://github.com/odango-chan/ca-agent-demo/tree/main/artifacts/reviews/20261123-scheme-c-final).

The historical Modify run completed two Owner occurrences and verified the QoS delta. It does not qualify this Python port or establish Production Admission. The current Owner publication includes the v1alpha4 Receipt/Commit and Evidence contracts, but this Python port has not yet been exercised against the live Host/Provider.

## Scope and private context

The Host authenticates/classifies the event, retains the exact original 5GSM PDU Session Modification Request (0xc9), and binds SUPI / PSI / current session generation. The Owner—not the Skill or Host—decodes the requested QoS target.

The Skill request contains only `pduSessionId` and Host-classified `entryKind`. Raw N1 bytes and private transaction/session references are never request fields or Procedure arguments. The Host/typed Provider injects the exact retained N1 from trusted private Invocation context when dispatching `SSM.PARSE_N1_MODIFY`.

## Procedure semantics

1. `SSM.PARSE_N1_MODIFY` is READ. It decodes exactly one GBR QoS flow description and returns QFI, 5QI, GFBR and MFBR as canonical decimal strings.
2. `UPN.MODIFY_QOS_DELTA` is MUTATION. The Owner validates the target against the authoritative flow, applies PFCP Session Modification 52/53, and dispatches N1 0xcb plus N2 PDU_RES_MOD_REQ through the relay.

The Postcondition accepts only:
- `APPLIED`: `n1n2_dispatched="1"` and all six target fields exactly equal the parsed target.
- `ALREADY`: `n1n2_dispatched` is absent and all six authoritative fields exactly equal the parsed target.

A verified `ALREADY` result still carries the current Owner mutation receipt as `COMMITTED`; no PFCP or N1/N2 network dispatch is implied. `PFCP_APPLIED_N1N2_FAILED`, missing fields, a mismatched target or an unknown state cannot satisfy the Goal.

The Goal proves the Owner's exact transaction disposition, not RAN/UE acceptance and not an independent post-modification read. Later N2 Modify Response or N1 Modification Complete is a native continuation for the same Owner transaction and original Run; it is not a new Modify Skill entry.

## Runtime binding

The Host validates `schemas/modify-request.schema.yaml`, constructs the frozen `ModifyRequest`, supplies trusted SUPI and the effective action budget, and injects the two canonical Owner v1alpha4 Capability objects into `build_contract`. The event type is supplied by the Host; no unverified Nsmf event name is invented here.

Resolver / `when.py` integration is not included because the Python Runtime currently executes an already-selected Procedure. The Skill does not create Capability identities; the Procedure resolves only declared objects through `ctx.capability()`.

Skill action ceiling: `max_actions=16` for two Owner occurrences. Host-owned Reconcile READs share the effective Host budget and are accounted by the Host.

See [source mapping](references/source-mapping.md) for the full YAML-to-Python mapping.
