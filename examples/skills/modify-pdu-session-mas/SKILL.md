---
name: modify-pdu-session-mas
description: Development-only Python syntax migration of the MAS PDU Session Modify Skill.
---

# Modify PDU Session — MAS Scheme C

**Migration status:** syntax experiment only; not executable and not production-qualified.

This Skill is migrated from the CA-SL v1alpha5 source snapshot pinned in
the migration record at ../../../docs/experiments/modify-pdu-session-mas-migration.md.
The source snapshot was exercised through an explicit Development Closure in
the isolated Scheme C Create → Modify → Release E2E. That evidence is not
production qualification: the source declares NOT_QUALIFIED / NOT_LINKABLE,
and the E2E report records production qualification as blocked.

## Scope

Modify an already admitted PDU Session from the exact retained 5GSM PDU Session
Modification Request (0xc9). The Host authenticates and classifies the
business event, retains the original N1, and binds the exact SUPI / PSI /
session generation.

The Skill does not parse NAS, derive or fabricate QoS values, create an SM
Context, or expose Host / Owner correlation handles. The Owner decodes the
requested QoS target from the retained N1.

## Entry variants

The Host constructs entryKind after authenticating and classifying the event:

- UE_INITIATED
- AMF_INITIATED
- NETWORK_TRIGGERED

All three variants converge on the same two Owner occurrences. The caller
cannot choose or forge this classification.

An N2 Setup Response or N1/N2 Modify completion for an already pending Owner
occurrence is a continuation of the original Run, not a new Modify entry.

## Owner occurrences

1. **Read / decode — SSM.PARSE_N1_MODIFY**
   - Receives the exact retained N1 (n1_sm).
   - Returns qfi, five_qi, gfbr_ul, gfbr_dl, mfbr_ul, mfbr_dl, and
     requested_kind.
   - A decode failure, non-0xc9 request, missing flow description, or
     multiple flow descriptions fails closed.
   - This is read-only and maps to Runtime Observation, even though the
     legacy CA-SL source represented it with an operation node.

2. **Mutation — UPN.MODIFY_QOS_DELTA**
   - Receives the parsed target without re-decoding or deriving values in the
     Skill.
   - The Owner validates the target against the authoritative flow, applies
     PFCP Session Modification 52/53, and dispatches N1 0xcb plus N2
     PDU_RES_MOD_REQ through the relay.
   - Completion requires the relay's Namf Transfer to be accepted.
   - Returns qos_delta_state and the applied target.

## Completion semantics

The Skill's goal is narrowly pdu_session.qos_delta_applied:

- APPLIED: PFCP Update QER was accepted and native N1/N2 Modify was
  dispatched (n1n2_dispatched == "1").
- ALREADY: the Owner authoritatively proved that the exact target was
  already in force; no PFCP or N1/N2 dispatch occurred.
- PFCP_APPLIED_N1N2_FAILED, an unknown state, a missing target field, or a
  field mismatch cannot satisfy the goal.

The applied target must exactly match the parsed target field by field:
qfi, five_qi, gfbr_ul, gfbr_dl, mfbr_ul, mfbr_dl.
Values are canonical decimal strings; compare them as strings without
integer conversion, floating point, or normalization.

**APPLIED is not RAN/UE acceptance and is not an independent target-state
read.** RAN modification confirmation and independent target-state verification
are separate evidence levels. This Skill does not claim either from the
Mutation result alone.

## Execution boundary

All external effects remain behind the declared Owner/Provider Capabilities and
Host authorization. The Skill must not access network, filesystem, subprocess,
NAS/NGAP codecs, SBI transport, or private Host/Owner state directly.

This folder is a syntax and semantic-mapping experiment. The current Runtime
design does not yet provide all interfaces required by this Skill; see the
migration record. Do not install or execute this package.
