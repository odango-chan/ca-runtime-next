# Self-review: independent-implementation feasibility of the Python-native v0.1 design closure

- **Document type:** Author self-assessment, not an independent review, not an APPROVE and not a design freeze
- **Repository:** odango-chan/ca-runtime-next
- **Subject:** PR #16 closing design revision (`docs/design/python-native-skill-authoring-v0.1.md` and `docs/adr/0004-python-native-skill-authoring-v0.1.md`)
- **Revision base reviewed before this revision:** `047248cdc025bc315c79dacb546b31baa5ca4089`
- **Target base:** `main @ c006e773e8105eb608685bee65b8e94b13cc0992`
- **Date:** 2026-12-09

## 1. Purpose and method

The integration review at `047248c` found four P1 design gaps and five P2 clarifications. The maintainer then requested a final design closure that a DSH implementer, without prior design-discussion context, could implement directly.

This self-review asks one question:

> Given only the revised design document, ADR 0004, the existing `main` Runtime source and tests, the PR #15 prototype (as read-only evidence), and the pinned Owner/Provider artifacts, can an implementer build the v0.1 Runtime without inventing a key control semantic, result state, Schema rule or acceptance criterion?

The method was:

1. Read the complete design document, ADR 0004, `main` model/runtime source, all existing tests, ADR 0001/0002/0003, PR #15's `nodes.py` and MAS fixture, and the pinned Owner/Provider contracts and Schemas.
2. Walk the twelve required design questions and the four P1 / five P2 findings against the revised sections.
3. Extract every concrete fixture value from the design (request, 15 call arguments, 15 outputs, 16 Nodes, expected statuses) and validate it against the actual pinned Owner/Provider Schemas with a local ad-hoc script (not committed).
4. Validate the pinned Capability/Callable/guarantee mappings against the actual Owner 1.6.0 package and Provider v3 catalog.
5. Run document structural checks: section numbering, cross-reference resolution, fence balance, required-token presence, no placeholder marker, and the OPEN/Draft/Proposed status assertions.

## 2. Automated design-consistency results

The ad-hoc check ran 204 assertions with 0 failures. Categories:

| Check category | Result |
|---|---|
| Document structure, section cross-references, fence balance, no placeholders | PASS |
| P1-01..P1-04 and P2-01..P2-05 are present and mapped to sections/tests | PASS |
| Required token/type/signature coverage (`ValidatedSkillModule`, `RegisteredSkill`, `SchemaRegistry`, `SchemaResolver`, `CommitProof`, `DispatchState`, `ExecutionKernel`, `PredicateEngine`, `STALE_GOAL_CHECK`, `NODE_RETURNED_WITHOUT_TRANSFER`, etc.) | PASS |
| 13 Owner Capability -> Callable mappings and MUTATION effects match the pinned Owner 1.6.0 `capability-contracts.yaml` | PASS |
| 13 Owner Evidence guarantee IDs exist in the pinned Owner 1.6.0 `evidence-guarantees.yaml` | PASS |
| 13 fixture Owner outputs validate against the exact pinned Owner output JSON Schemas (including `const` values such as `validated: "1"`, `phase: "SKIPPED"`, `lifecycle: "OPERATIONAL"`, `up_anchor: "1"`, `ue_addr: "1"`, `charging_ref: "1"`, `n3_synced: "1"`, `last_event: "1"`) | PASS |
| 13 fixture Owner input argument maps validate against the exact pinned Owner input JSON Schemas | PASS |
| NAS Decode fixture output validates against the pinned Provider v3 Decode output Schema | PASS |
| MAS Context fixture output validates against the pinned Provider v3 Context result Schema | PASS |
| Provider Callable -> Capability -> output SchemaRef bindings match the pinned Provider v3 catalog | PASS |
| Fixture request/decode/context/output values are JSON-round-trippable | PASS |
| 16-Node / 15-Capability-call table and 13+2 effect split are present | PASS |

One important correction made during this check: the pre-existing PR #15 Fake Host fixture used synthetic Owner output values that do **not** satisfy the pinned Owner schemas (for example `validated: "true"` instead of the `const "1"`, `phase: "NOT_REQUIRED"` instead of the `const "SKIPPED"`, `lifecycle: "CREATED"` instead of the `const "OPERATIONAL"`, `ue_addr: "10.0.0.1"` instead of the `const "1"`, `charging_ref: "charging-step-skipped"` instead of the `const "1"`). The revised design pins schema-valid values in Section 13.6. This matters because the design requires the Host to validate results against the exact output Schema and the downstream inputs would otherwise fail.

The check script is intentionally local/ad-hoc and is not part of the repository diff. Its conclusions depend on the local pinned artifacts; the fixture lock in the implementation phase is the durable reproduction mechanism.

## 3. P1/P2 closure assessment

### P1-01 - source loading and AST execution boundary

Closed. The design now specifies:

- `SkillSource` with byte identity and SHA-256;
- `parse_skill -> validate_skill -> lower_skill -> register_skill -> run_nodes`;
- construction-guarded `ParsedSkillModule` / `ValidatedSkillModule` / `LoweredSkillModule` / `RegisteredSkill`;
- AST-based decorator collection and entry discovery, never Python import-time decorator application;
- a lowered, decorator-free compiled image with injected canonical constants;
- rejection of a raw `ModuleType`, function, path or partially validated artifact;
- an explicit ban on module-level executable statements and on `contract.py` import execution;
- explicit runtime backstops and diagnostic codes.

An implementer no longer has to guess when validation happens relative to module execution, how Nodes are collected, or what the entrypoint accepts.

### P1-02 - Schema Registry and canonical binding

Closed. The design specifies exact `SchemaRef` identity and versioning, immutable `SchemaRegistry`, `SchemaResolver`, `CapabilityBinding` input/output/Evidence/Receipt metadata, request Schema validation, Predicate bindings Schemas, fixture-origin refinement rules, deterministic `.pyi` generation, and exact `C.NAME` / `P.NAME` resolution and lowering. The Schema-registry digest participates in the contract/module identity, so a mismatch is detectable before execution.

Residual implementation work is to materialize the real registry files and pinned refs; the design does not leave the resolver responsibility ambiguous.

### P1-03 - per-call result and evidence binding

Closed. The design fixes `call_id` allocation, `DispatchState`, `UseResult`, `CallRecord`, `CommitProof`, `VerifiedEvidence`, the complete per-call state table, READ/MUTATION differences, DENIED/pre-dispatch semantics, verified NOT_COMMITTED semantics, OUTCOME_UNKNOWN semantics, traceability invariants, and the no-fabrication rules. In particular, a never-dispatched call has no mutation/receipt/proof/commit state/output, and NOT_COMMITTED requires a verified receipt and proof.

### P1-04 - shared runtime execution kernel

Closed. The design requires extracting one `ExecutionKernel` and one `PredicateEngine` from `ExecutionContext`, with a legacy adapter and a Node adapter delegating to the same governed operations. It fixes the kernel state, operations, transition table, ownership matrix, conformance obligations and a legacy-vs-Node equivalence test. A Node adapter that copies `_block`, `_advance`, `_record_mutation`, `_valid_prior_mutation`, `_verify_ref`, `_goal_failure_reason` or `_finish` is explicitly rejectable.

### P2 closure

- P2-01: effective budget is exactly `min(Invocation.action_budget, max_actions)` when the Skill ceiling exists, otherwise the Host budget; refund only on `dispatched=False`; Host Reconcile reads share the Host-authoritative ledger.
- P2-02: `CHECK_EXCEPTION -> UNKNOWN -> UNRESOLVED` is preserved; non-`Verdict` returns are `INVALID_CHECK_RESULT -> FAILED`; missing Evidence is UNKNOWN; malformed binding shape is FAILED.
- P2-03: structural limits are enumerated, and the design explicitly refuses to call them CPU/memory execution bounds or a sandbox.
- P2-04: request vector, 15 call arguments, 15 schema-valid outputs, expected statuses, receipts/proofs/Evidence counts, budget figures and negative variants are pinned.
- P2-05: PR #15 is explicitly non-normative and not a merge target; its incompatible API cannot be reused; an owner disposition decision is required after acceptance.

## 4. Can an implementer answer the twelve questions without inventing semantics?

| # | Implementer question | Answer supplied | Residual judgement expected |
|---:|---|---|---|
| 1 | Source-to-Run lifecycle | Stages, artifacts, guards, failure codes | Low: implement per code blocks |
| 2 | Automatic `@node` assembly | AST decorator collection and lowering | Low |
| 3 | Entry discovery | Zero in-degree, graph rules | Low |
| 4 | `ctx.use()` argument/Schema checks | Static + pre-dispatch + Host + defensive output check | Low; choose JSON Schema subset already listed |
| 5 | Immediate `ctx.next()` exit | Return-token lowering, runner loop, negative grammar | Low |
| 6 | Cross-Node references | Capture ids, read-only Run store, lowering | Low |
| 7 | Branch dominance | Statement CFG, inter-Node CFG, dominator algorithm, join/refinement rules | Medium: implement standard dominators; acceptance tests pin behavior |
| 8 | UNKNOWN blocking later mutations | Blocker, kernel transition table, runner | Low |
| 9 | Host Reconcile | Host-internal flow and kernel handling, no Runtime API | Low; no Reconcile transport is implemented by Runtime |
| 10 | Receipt/Commit Proof/Evidence verification | Exact field checks, sources, traceability, failure mapping | Low |
| 11 | Goal PASS | Epoch, recording, stale/incomplete gate, terminal table | Low |
| 12 | Full MAS Create Fake Host | Exact 16/15/13 sequence, arguments, outputs, statuses, assertions, negative variants | Low-medium: fixture files and lock must be created per Section 13.2/13.10 |

The one area where an implementer could diverge without careful reading is the dominance/dataflow analysis: the design fixes the rule and the diagnostics, but the algorithm has several equivalent implementations. The test plan (Section 14.5) pins the observable accept/reject behavior, which is the right level for a design contract. A second area is the exact JSON Schema subset and refinement check; the subset is listed, but the implementation must choose a validator that implements it exactly. Section 14.6 pins the expected accept/reject cases.

## 5. Residual risks and open items (not design blockers)

1. **No implementation or passing Fake Host fixture exists.** This is intentional. The design is a target, not a claim.
2. **Fixture-local files and fixture lock do not exist yet.** Section 13 pins IDs and values, but the request Schema, projection Schema, three Predicate binding Schemas, Predicate registry, Provider Host binding file and lock must be committed before acceptance. This is the main remaining implementation-phase artifact gate.
3. **Dominator/Schema-subset implementation choices.** The design fixes behavior; equivalent implementations are allowed but must pass Sections 14.5-14.6.
4. **Call-id correction requires care during kernel extraction.** The existing internal `len(self._calls) + 1` allocation can reuse ids after failures. The design fixes it to a monotonic sequence and requires existing legacy behavior to remain otherwise unchanged. The implementer must update both adapters and prove legacy tests still pass.
5. **PR #15 disposition is not performed.** It requires an explicit owner decision after ADR 0004 acceptance; this revision only forbids reusing its API for v0.1.
6. **Sequencing gate remains open.** ca-agent-next #197 is not complete. This design-only revision was made under explicit maintainer instruction and does not authorize implementation or E2E work.
7. **Security and resource bounds remain explicit non-claims.** Trusted source only; no sandbox; no CPU/memory cap. A future untrusted/bounded requirement needs a separate design.
8. **Independent review is still required.** This self-review cannot substitute for it; no APPROVE or freeze is implied.

## 6. Self-assessment verdict

By this author self-assessment, the revised design is **implementable without inventing the key control semantics**, provided the implementer also has the pinned Owner/Provider artifacts and follows the test plan. The four P1 findings and five P2 clarifications are addressed at the design level, and the fixture data is now schema-valid against the actual pinned contracts.

This is **not** a claim that:

- the design is accepted or frozen;
- ADR 0004 is approved;
- the implementation exists or passes;
- the Fake Host fixture passes;
- PR #16 is ready to merge or leave Draft;
- the sequencing gate in Issue #13 / ca-agent-next #197 is satisfied.

The next required step remains an independent review of the exact revised head, followed by the maintainer's decision. PR #16 stays OPEN / Draft; PR #15, ca-skills #105, the YAML E2E and all pinned external contracts remain untouched.
