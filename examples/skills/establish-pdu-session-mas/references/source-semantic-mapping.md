# Source semantics and Python migration boundaries

## Source and target

- Source Skill: `ca-skills/examples/skills/establish-pdu-session-mas`
- Source language: historical CA-SL v1alpha5; retained as read-only semantic
  material, not accepted as a Runtime Next input format.
- Target: Python Runtime Next, based on `ca-runtime-next/main` after Runtime
  Procedure/Evidence PR #6 and toolchain PR #8.
- Owner dependency: OpenAMSM MAS package 1.6.0, not the older v1alpha4 package.

The old source request schema is not copied. In particular, its integer
`requestType` is not the current 3GPP SBI field. The Rel-19
`SmContextCreateData.requestType` is an optional string enum; the initial
request value is `INITIAL_REQUEST`. See [3GPP TS 29.502 Rel-19 OpenAPI
component](https://itecspec.com/3gpp/29.502/s/a.2) and the central
[CA-SL Create example correction](https://github.com/odango-chan/ca-agent-next/pull/52).

## Node and semantic mapping

| Source step | Python Node | Preserved behavior |
|---|---|---|
| validate-subscription | `validate_sm_subscription` | First Owner Operation; no invented Session ABSENT check |
| secondary-auth | `skip_secondary_authentication` | Always passes `required="0"` |
| create-sm-context | `create_sm_context` | Carries Owner `sub_summary` into `subSummary` |
| register-uecm | `register_uecm` | Uses the session keys returned by context creation |
| create-sm-policy | `create_sm_policy` | Fixed Owner input `pduSessionType="IPV4"` |
| decide-anchor | `decide_upf_anchor` | Explicit anchor output is passed to address allocation and N4 creation |
| allocate-address | `allocate_ue_address` | Uses `allocator="LOCAL_POOL"` and Owner anchor result |
| update-sm-policy | `update_sm_policy` | Carries policy association, session keys and allocated address |
| charging | `complete_charging_step` | Checks only `charging_ref="1"`; no reservation claim |
| create-up-session | `create_n4_session` | Requires `est_done="1"` and a nonzero N4 SEID |
| signal-ue-an | `signal_ue_and_an` | One Owner call; Host owns same-Invocation N1/N2 continuation |
| modify-up-session | `synchronize_n3` | Requires `n3_synced="1"` |
| emit-events | `record_establishment_event` | Uses 1.6.0 establishment-event Capability, not historical combined ID |

Each Operation is a MUTATION under the published 1.6.0 ToolCatalog and must
return a valid Receipt/Commit Proof. Each Node immediately validates its own
Evidence Guarantee. The terminal Goal checks the final event evidence only
because all prior step gates have already passed in this linear Procedure.
Earlier evidence is not re-verified at the terminal stage: Owner guarantees
have a 10-second freshness bound, and the Host may wait for the SSM continuation.

## Important unresolved source fact

The old Skill's Precondition also constrained requested PDU Session Type to
IPv4 and SSC mode to 1. Those two N1-derived facts are not fields of the
3GPP `SmContextCreateData` JSON component. The Skill does not parse NAS and
must not infer them from the binary payload. The Python precondition therefore
requires a separate Host-verified profile fact:

- `requestedPduSessionType == "IPV4"`
- `requestedSscMode == 1`

If the fact is absent, the precondition returns UNKNOWN and the Run performs
zero Owner operations. If it says another profile, the Run fails before any
mutation. The current production Host/Codec binding for this Create profile is
NOT_RUN; until that is supplied, this example is not production executable.

## Runtime and qualification limits

- The Runtime Next prototype's `when.py` is Python. This is not the formal
  CA-SL 1.6.0 authoring rule, where `when` is a CEL field in
  `assurance/contract.yaml`.
- The prototype's `SkillContract` does not yet carry a generic enforced
  `maxActions` budget. This Procedure has a fixed 13-Operation path and the
  tests assert 13 is below the historical source limit of 32.
- The Host must wait for and correlate the matching SSM/N1/N2 completion inside
  the same Invocation. The Skill does not create a Wait node or a second Run.
- Test Owner tests prove local Python mapping only. They do not prove live
  OpenAMSM, PFCP, real Host continuation, or production receipt/reconcile.
