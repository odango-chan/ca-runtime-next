# ADR 0004: Python-native Skill authoring v0.1

- **Status:** Proposed in PR #16; not accepted until independent design review. Closing revision still OPEN / Draft.
- **Date:** 2026-12-09 (closing revision; original proposal 2026-12-09)
- **Scope:** Future Node-mode authoring and source pipeline for ca-runtime-next 0.x
- **Supersedes if accepted:** Conflicting authoring conventions in the prototype proposal ADR 0003 and the no-AST authoring boundary in ADR 0001, for the future v0.1 Node-mode API only
- **Does not change:** `main`, ADR 0001, ADR 0003, PR #15, ca-skills #105, ca-agent-next, CA-SL 1.6.0, the Compiler `/2` contract, Owner MAS 1.6.0 or the current YAML E2E

## Context

The repository contains two intentionally isolated proposals with incompatible authoring contracts:

- PR #15 implements an executable prototype using `@node(entry=True)`, explicit `ctx.use(..., bind="name")`, runtime Node output references, a `BaseException` transfer signal and no AST/Graph IR.
- PR #16 proposes AST-derived assignment capture, a statically inferred entry Node, binding-level CFG analysis, a pre-import source pipeline, a Schema registry and canonical Predicate references.

Issue #13 asked that the earlier `@procedure` / `@node` / `@check` model be preserved unless design review changed it. PR #16 is that explicit design review; it must not silently rewrite accepted decisions or imply that the competing prototype was merged.

An independent integration review at PR #16 head `047248c` found four P1 gaps and five P2 clarifications. This closing revision resolves them at the design level. It remains documentation-only: no Runtime implementation, no Fake Host acceptance pass, no merge, no Ready transition, no APPROVE and no design freeze.

## Decision proposed

For the future v0.1 Node-mode authoring API and Runtime slice:

1. Use top-level `@node` functions. Infer exactly one entry from the validated graph's unique zero-in-degree Node. Do not use `@node(entry=True)`. Collect Nodes from the AST, never by importing the module.
2. Use `ctx.use(C.CAPABILITY, **keyword_arguments)` for both READ and MUTATION. Capture a result from one simple assignment through the AST transformation; no explicit `bind=` argument is accepted.
3. Use canonical `PredicateRef` values from a bound Predicate registry. Define `PredicateContract`, `PredicateEvidenceSlot`, `PredicateRegistry` and the separate Node-mode `NodeSkillContract`; do not expose `@check` or arbitrary Procedure-local predicate evaluators. Retain the existing `CallStatus`, `CommitState`, `Verdict` and `RunStatus` enum names and values.
4. Use ordinary `if / elif / else` and statically declared `ctx.next(node_name)` targets.
5. Lower `ctx.next()` and terminal calls to private return tokens from the current Node. Do not implement transfer with a `BaseException` signal. Reject `try`, `except`, `finally`, `with`, async, arbitrary helper calls and all syntax that can intercept or override the transfer.
6. Capture outputs in a Run-scoped, read-only Node namespace. Prove binding-level dominance for the exact assignment site, not only producer-Node dominance. Require `call_status is CallStatus.OK` before business output fields are read.
7. Keep Capability/Schema identity canonical. Derive argument validation, output typing, Evidence guarantees and Receipt policy from the bound contracts; do not add a second Schema source.
8. Preserve Host ownership of authorization, dispatch accounting, Owner proof, Receipt and Reconcile. `ctx.unknown()` is only a terminal UNRESOLVED marker. No Skill-side automatic retry is allowed.

The integration-review closure adds these decisions:

9. **Pre-import source pipeline (P1-01).** A Skill is loaded as source bytes (`SkillSource` with SHA-256 identity), parsed, validated, lowered, registered and only then executed. The public stages are `parse_skill -> validate_skill -> lower_skill -> register_skill -> run_nodes`. `ValidatedSkillModule`, `LoweredSkillModule` and `RegisteredSkill` are construction-guarded artifacts. `run_nodes` accepts only a `RegisteredSkill`; it MUST reject a raw imported `ModuleType`, a function, a path or a partially validated artifact. The module is never imported, its decorators are never applied by Python import machinery, and module-level executable statements are rejected. Lowering compiles only the already validated, decorator-free function definitions in a private namespace with injected canonical constants.
10. **Schema registry and canonical aliases (P1-02).** Add `SchemaRef` with exact `(schema_id, version)` identity, an immutable `SchemaRegistry`, and a `SchemaResolver` bound through `NodeSkillContract`. Capability input/output Schemas, the request Schema and Predicate bindings Schemas resolve through the same exact registry. `C.NAME` and `P.NAME` resolve to exact canonical `CapabilityBinding`/`PredicateBinding` objects; alias resolution happens in the validator and is constant-folded during lowering. Fixture-only Schemas use a dedicated `urn:ca-runtime-next:fixture:` namespace and may only refine, never replace, canonical Schemas. `.pyi` stubs are generated deterministically from the resolved Schemas and the validated module without importing either.
11. **Per-call result and proof binding (P1-03).** Add a Run-scoped monotonic `call_id`, `DispatchState`, `CommitProof`, `CallRecord` and a read-only `UseResult` view that exposes call status, commit state, Receipt, Commit Proof, MutationRecord, prior mutation, Evidence and only Schema-validated output. A never-dispatched call has no MutationRecord, Receipt, Commit Proof, commit state or business output. `NOT_COMMITTED` requires a Host-verified Receipt and Commit Proof. `OUTCOME_UNKNOWN` is preserved and blocks the Run. Every result is traceable to one call id and its exact Evidence/Receipt binding.
12. **One shared execution kernel (P1-04).** Extract the governed state machine from `ExecutionContext` into a private `ExecutionKernel` plus a private `PredicateEngine`. The legacy `run_procedure` adapter and the new `NodeExecutionContext`/`run_nodes` adapter MUST delegate to the same kernel for call dispatch, mutation tracking, Receipt/Commit Proof verification, Evidence verification, Observation epoch, action budget, UNKNOWN, Reconcile outcome handling, Goal gate and terminal outcome. No second simplified state machine and no copied governed methods are permitted. Kernel-level transition tests and a legacy-vs-Node conformance test are acceptance conditions. Existing `run_procedure` behavior is preserved except for a documented monotonic call-id correction.
13. **Budget, Predicate exception and bounds decisions (P2-01 to P2-03).** The effective action budget is exactly `min(Invocation.action_budget, contract.max_actions)` when `max_actions` is set, otherwise the Host budget; the Host remains authoritative including internal Reconcile reads, and only an explicit `dispatched=False` refunds an action. Predicate exception mapping preserves the existing `CHECK_EXCEPTION -> Verdict.UNKNOWN -> UNRESOLVED` behavior; a non-`Verdict` return is `INVALID_CHECK_RESULT -> FAILED`; missing Evidence is UNKNOWN, invalid binding shape is FAILED. Source/AST limits bound structure only; v0.1 does not claim CPU/memory-bounded execution or a sandbox.
14. **Reproducible MAS Create fixture (P2-04).** Pin the exact request vector, per-call argument projections, schema-valid Fake Host outputs, expected statuses, Receipt/Evidence/Commit-Proof counts, budget figures and negative variants. The fixture-local request Schema, projection Schema, Predicate binding Schemas, Predicate registry, Provider Host binding file and fixture lock are implementation artifacts that must be materialized and hash-locked before acceptance is claimed.
15. **PR #15 disposition (P2-05).** PR #15 remains an unchanged OPEN / Draft prototype but is NOT the v0.1 normative contract and NOT a merge target. Its `entry=True`, `bind=`, `BaseException` transfer and raw-module entrypoint MUST NOT be reused for v0.1. After ADR 0004 acceptance and before or with a v0.1 implementation PR, the maintainer must make one explicit follow-on disposition: close PR #15 as superseded historical prototype evidence, or keep it labeled non-mergeable historical evidence. It must not remain an equally mergeable implementation of the same public authoring API.

The complete authoring signatures, lifecycle, AST grammar, Schema rules, per-call state table, kernel transition/ownership tables, fixture pins and test acceptance criteria are specified in `docs/design/python-native-skill-authoring-v0.1.md`.

## Relationship to earlier decisions

- ADR 0001 remains the accepted baseline for the original `run_procedure` prototype until this amendment is accepted. This proposal does not change `main` and does not silently amend ADR 0001.
- ADR 0003 remains attached to the PR #15 prototype history. PR #15 remains OPEN / Draft and is not modified, closed, merged or automatically reused by this proposal.
- If ADR 0004 is accepted, PR #16 becomes the normative v0.1 authoring design for the next implementation slice. That supersedes only the conflicting authoring conventions for future Node-mode work; it does not invalidate PR #15's prototype evidence.
- The existing `run_procedure` prototype is not migrated or removed here. No compatibility adapter or dual authoring syntax is part of v0.1. The shared kernel extraction is an internal refactor of both paths, not a public compatibility layer.
- This ADR does not modify ca-skills #105, the current YAML E2E, ca-agent-next, CA-SL 1.6.0, the Compiler `/2` contract or any Owner package.

## Sequencing and authorization

Issue #13 and ca-agent-next #197 require the YAML E2E to complete before Python-native implementation work resumes. This closing revision was performed as design-only work under explicit maintainer instruction while #197 is still OPEN. It does not satisfy or bypass that gate.

The following remain gated and are not authorized by this ADR:

- implementing the kernel extraction, source pipeline, validator, lowerer, Node Runtime, Predicate engine, `.pyi` generator or Fake Host;
- claiming a MAS Create Fake Host acceptance pass;
- merging PR #16, marking it Ready, approving ADR 0004, releasing or tagging;
- modifying PR #15, ca-skills #105, ca-agent-next or the YAML E2E.

## Consequences

- Python remains the visible authoring language, but the accepted syntax is a closed subset validated before execution.
- Static analysis and lowering are required for Node discovery, result capture, CFG construction, binding-level dominance, status refinement and Schema-aware diagnostics.
- The control-transfer guarantee is defined by AST lowering to return tokens plus a grammar that excludes cleanup/exception interception constructs.
- The Predicate registry and Schema registry are explicit contract boundaries; they must be resolved from canonical bound contracts and must not duplicate Assurance or Schema sources.
- Fixture-only Schemas and Predicate bindings are permitted only in a dedicated fixture namespace and only as refinements; they cannot replace published contracts.
- Host remains the sole authority for mutation reconciliation. A verified NOT_COMMITTED outcome does not authorize an automatic retry; a retry requires a new explicitly requested and re-authorized Invocation with a linked Receipt.
- A never-dispatched call cannot be represented as a mutation or as NOT_COMMITTED; uncertainty is preserved rather than guessed.
- AST validation and resource limits are not a security sandbox. Only trusted Skill source may execute in-process; untrusted generated code requires a separate OS/process isolation design.
- MAS Create is a Fake Host acceptance fixture only. It is not Runtime business logic, real Owner/Provider integration, or current YAML E2E evidence.
- The shared-kernel extraction changes internal structure while preserving legacy governed behavior; a conformance test is required to prove that no second state machine was introduced.

## Acceptance before implementation

- An independent review of the closing revision finds no unresolved P1 in the design and the maintainer explicitly accepts ADR 0004.
- The exact public signatures, construction-guarded artifacts, per-call state table, Schema resolution rules, kernel ownership and transition table are unambiguous and internally consistent.
- Immediate transfer, exception/context-manager rejection, binding-level dominance and status-sensitive output availability are testable and unambiguous.
- Predicate resolution, Evidence derivation, Receipt/Commit Proof verification and Host Reconcile responsibilities are explicit.
- The effective action budget, Predicate exception mapping and structural-versus-execution bounds are explicit.
- MAS Create artifact pins, exact request/argument/output/state baseline and the fixture-local materialization gate are independently checked.
- PR #15 disposition is recorded and its incompatible API is excluded from the v0.1 implementation target.
- No Runtime implementation begins until the design is accepted, the sequencing gate is satisfied and the user authorizes the implementation phase.
