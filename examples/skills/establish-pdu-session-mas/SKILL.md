---
name: establish-pdu-session-mas
description: Establish an initial IPv4 PDU session through the OpenAMSM MAS Owner using the Python Runtime Next prototype. Use only when the Host supplies an authenticated SUPI, an INITIAL_REQUEST Create SM Context event, and trusted IPv4/SSC mode facts.
---

# Establish PDU Session (MAS)

## Status

This is a Python Runtime Next migration example, not a CA-SL 1.6.0 authoring
package and not a production-qualified Skill. It uses the current OpenAMSM MAS
Owner 1.6.0 public Capability/Callable package as its external execution
contract. The historical ca-skills YAML source is retained only as a semantic
reference; no v1alpha5 compatibility path is implemented.

## Purpose

Establish one initial IPv4 PDU session for a Host-authenticated UE subject.
The Skill orchestrates the MAS Owner's published operations. It does not send
SBI requests, parse NAS/NGAP, access files or databases, or implement its own
network retry/compensation logic.

## Selection and input

The Python prototype selects only:

- Event type: `nsmf.create-sm-context`
- Request type: `INITIAL_REQUEST` (optional in the 3GPP request schema; absent
  values do not select this Skill)

The Host supplies the typed Create SM Context request and authenticated
`ctx.subject.supi`. The request's own `supi` field is never trusted for Owner
arguments. The precondition also requires a Host-verified profile with
`requestedPduSessionType=IPV4` and `requestedSscMode=1`. If that profile is
absent, the Run is UNRESOLVED and no Owner operation is called.

The profile is not part of the 3GPP `SmContextCreateData` JSON component. The
Host must obtain it from an authoritative N1/Codec or equivalent trusted fact;
the Skill must not decode N1 itself. This production input binding is currently
NOT_RUN and is a release blocker.

## Deterministic Procedure

The Procedure performs 13 Owner MUTATION operations in this order:

1. Validate subscription.
2. Skip secondary authentication with `required="0"`.
3. Create SM context.
4. Register UECM.
5. Create SM policy.
6. Select UPF anchor.
7. Allocate UE address.
8. Update SM policy.
9. Execute the Owner charging step.
10. Create N4 session.
11. Signal UE and access network.
12. Synchronize N3.
13. Record the establishment event.

Each operation is followed immediately by its matching Owner Evidence
Guarantee check. A failed, denied, missing-receipt, or unverifiable result
stops the Procedure; UNKNOWN is never converted to PASS. The final Goal checks
the terminal establishment-event evidence after all 12 earlier step gates have
passed. Earlier evidence is checked at its own step rather than revalidated at
the end, because Owner Evidence Guarantees have a 10-second freshness bound
and the Host may wait for the SSM continuation.

## Important semantic boundaries

- `SC.VALIDATE_SUBSCRIPTION` is the first Owner Operation. There is no
  additional fabricated “Session ABSENT” check.
- `SAA.SECONDARY_AUTH` always receives `required="0"` for this Skill.
- `CA.CREATE_CHARGING` currently proves only the Owner's local skipped-step
  marker. It does not prove a Charging Reservation was created.
- `SSM.SIGNAL_UE_AN` is one Operation in the same Invocation. The Host owns
  correlation and continuation; it must not create a second Skill Run.
- The final `SE.EMIT_EVENTS` Capability is the 1.6.0 establishment-event
  Capability, not the historical combined event Capability ID.
- The Host verifies every Mutation Receipt and Evidence Guarantee. The Skill
  never constructs receipts or evidence references.

## Qualification boundary

The per-Skill tests use a Test Owner that enforces the published 1.6.0 input,
output, Effect, Receipt and Evidence shapes. They prove Python mapping and
Runtime semantics only. They do not prove a live OpenAMSM deployment, actual
PFCP/N1/N2 execution, production Host continuation, or production profile
verification.

See [Owner 1.6.0 binding](references/owner-mas-1.6.0-binding.md) and
[semantic migration notes](references/source-semantic-mapping.md).
