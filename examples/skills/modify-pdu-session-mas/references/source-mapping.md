# MAS PDU Session Modify — YAML to Python mapping

## Pinned source and evidence

- Python port source snapshot: `odango-chan/ca-skills@8f5679afe4bc434333ec6e028f7bf7f06b199c1b`.
- Historical Development E2E Skill source: `odango-chan/ca-skills@494b05f` (PR #84); historical final report: `ca-agent-demo/artifacts/reviews/20261123-scheme-c-final`.
- Published Owner package: `env-openamsm/contracts/mas/v1alpha4`; Capability binding source: `ca-client-tools/contracts/owner/openamsm-mas/v1alpha4/capability-contracts.yaml`.
- The later source snapshot relinks dependency / Predicate Schema identities to Owner v1alpha4 and adds the explicit `NOT_COMMITTED` route for the QoS mutation. The request Schema is byte-identical; the two Operation nodes, arguments and Predicate expressions remain aligned with the E2E pin.
- PR #85 statically verified the Owner-linked source with released `skillc v2.0.2`; live E2E against the later source and Python port remains NOT_RUN.

## Occurrence mapping

| CA-SL node | Python Node | Capability / Callable | Effect | Goal predicate / guarantee |
|---|---|---|---|---|
| validate-modify-request | validate_modify_request | none (Precondition) | - | modify_request_admitted |
| parse-n1 | parse_n1 | mas.ssm.n1.modify.parse / SSM.PARSE_N1_MODIFY | READ | n1_modify_parsed / ssm.n1-modify-parsed |
| apply-qos-delta | apply_qos_delta | mas.upn.up.qos.delta / UPN.MODIFY_QOS_DELTA | MUTATION | qos_delta_applied / upn.qos-delta-applied |
| verify-modify-completion | verify_modify_completion | none (Postcondition) | - | n1_modify_parsed + qos_delta_applied |

## Exact input/output semantics

- Skill request schema: only `pduSessionId` and `entryKind`.
- Trusted SUPI: `ctx.subject.supi`.
- Original 5GSM N1 0xc9: retained in Host-private context and supplied by the typed Provider; never passed as a Skill request field or Procedure argument.
- Parse arguments: `ue_identity`, `psi`, `parse_n1="1"`.
- Apply arguments: `ue_identity`, `psi`, `qos_flows_delta="1"`, and the six fields returned by Parse.
- The six fields are compared as exact strings; no integer conversion, rounding, inferred target or floating-point operation is allowed.

## Goal mapping

The final Goal requires both Host-verified results from the same Run:

1. Parse proves exactly one `qos_flow_descriptions` entry with nonempty QFI, 5QI, GFBR UL/DL and MFBR UL/DL.
2. Apply proves either:
   - `APPLIED` with `n1n2_dispatched="1"`; or
   - `ALREADY` with no `n1n2_dispatched` field.
3. The applied/authoritative QFI, 5QI, GFBR UL/DL and MFBR UL/DL all exactly equal the parsed target.

The intermediate checks use `goal=False`; the final Node re-evaluates both declared Goal Checks with named Evidence bindings after the last Operation. The final checks do not create a new Owner call or a synthetic Observation.

## Safety and budget

- `SSM.PARSE_N1_MODIFY` is READ and produces no Mutation Receipt.
- `UPN.MODIFY_QOS_DELTA` is MUTATION and must return a verified current Receipt/Commit proof for both APPLIED and ALREADY.
- A partial PFCP success with failed N1/N2 dispatch cannot satisfy the Goal. Preserve any known committed mutation record; do not retry automatically.
- A later N2 Modify Response or N1 Modification Complete resumes the same Owner transaction and original Run; it does not start a new Skill invocation.
- Skill action ceiling: 16. The happy path has 2 Skill-originated Owner occurrences; Host-owned Reconcile READs consume the same effective Host budget.

The 2026-11-23 historical Development E2E reported the 5QI 9→1, GBR 100000 and MBR 200000 QoS delta and PFCP 52/53. It had `commit_proof=ABSENT` on MAS mutations. The Python port's live Owner/Provider execution is NOT_RUN and production qualification remains blocked.
