# ADR 0004: Python-native Skill authoring v0.1

- **Status:** Proposed in PR #16; not accepted until independent design review. Second revision still OPEN / Draft.
- **Date:** 2026-12-09 (second revision; original proposal 2026-12-09)
- **Scope:** Future Node-mode authoring and source pipeline for ca-runtime-next 0.x
- **Supersedes if accepted:** Conflicting authoring conventions in the prototype proposal ADR 0003 and the no-AST authoring boundary in ADR 0001, for the future v0.1 Node-mode API only
- **Does not change:** `main`, ADR 0001, ADR 0003, PR #15, ca-skills #105, ca-agent-next, CA-SL 1.6.0, the Compiler `/2` contract, Owner MAS 1.6.0 or the current YAML E2E

## Context

The repository contains two intentionally isolated proposals with incompatible authoring contracts:

- PR #15 implements an executable prototype using `@node(entry=True)`, explicit `ctx.use(..., bind="name")`, runtime Node output references, a `BaseException` transfer signal and no AST/Graph IR.
- PR #16 proposes AST-derived assignment capture, a statically inferred entry Node, binding-level CFG analysis, a pre-import source pipeline, a Schema registry and canonical Predicate references.

Issue #13 asked that the earlier `@procedure` / `@node` / `@check` model be preserved unless design review changed it. PR #16 is that explicit design review; it must not silently rewrite accepted decisions or imply that the competing prototype was merged.

Two independent reviews at PR #16 head `4ed4e459c46b0d5ed8dc8d4724f1887f4c97c23c` found six P1 gaps and nine P2 clarifications. This second revision resolves them at the design level, including the project-control contradiction that made ca-agent-next #197 YAML E2E a prerequisite for the independent Python-native implementation. It remains documentation-only: no Runtime implementation, no Fake Host acceptance pass, no merge, no Ready transition, no APPROVE and no design freeze.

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

The second-review closure adds these decisions:

9. **Executable registration mechanism (P1-01).** A Skill is loaded as source bytes (`SkillSource` with SHA-256 identity), parsed, validated, lowered, registered and only then executed. `lower_skill` deep-copies and digest-checks the validated AST, applies only deterministic rewrites, compiles it with `compile()` (no execution), extracts exactly one `CodeType` per Node, and verifies the image at opcode level. `register_skill` creates one `types.FunctionType` per Node with a fresh private globals dict containing only `__name__`, `__doc__`, `__package__`, an empty `__builtins__` and immutable canonical slot bindings (canonical `PredicateRef`s, enum classes, private transfer/terminal tokens). C/P bindings are injected at registration, not at lowering. Annotations, defaults and decorators are rejected/stripped before compilation, so function creation evaluates no author code. `LoweredSkillModule` and `RegisteredSkill` are construction-guarded and carry `tree_digest`, `lowered_tree_digest`, `module_id`, `exec_image_digest`, `exec_namespace_digest` and `interpreter_tag`. A mutation between validation and lowering is `AST_DIGEST_MISMATCH`; a tampered image is `EXEC_IMAGE_INVALID`. The module is never imported; `procedure.py`/`contract.py` never enter `sys.modules`; no `.pyc` is written.
10. **Predicate aliases and nested Schema locations (P1-02).** Add `PredicateBinding(alias, ref, contract_digest)` and a frozen `SkillBindings` containing `capability_aliases`/`predicate_aliases` and their canonical objects. Aliases are unique per namespace, resolved only from the Host-bound contract, cannot be locally declared, shadowed or overridden, and are folded/captured at lowering. `SkillBindings.digest()` participates in `contract_id`. Replace `field_schema(ref) -> SchemaRef` with `SchemaLocation(root, pointer)`, `ResolvedSchema`, `FieldLookup`/`FieldStatus`, `locate`, `field_schema(parent, name)` and `item_schema(parent)`. Inline `header`/`projection`/`qosRules.items`/`sNssai` objects resolve as locations under the exact root `SchemaRef`; no synthetic canonical `SchemaRef` is created. `$ref` is transparent in pointer traversal, registry-bounded and acyclic. `.pyi` consumes locations.
11. **Current and prior mutation state split (P1-03).** `UseResult`/`CallRecord` separate the current attempt (`dispatch_state`, `call_status`, `commit_state`, `mutation`, `receipt`, `commit_proof`) from the prior-mutation namespace (`prior_mutation`, `prior_commit_state`, `prior_receipt`, `prior_commit_proof`, `prior_call_id`, `prior_invocation_id`). A `NOT_DISPATCHED` call has no current mutation state; a verified dedupe/reconcile resolution fills only `prior_*`; historical COMMITTED is not a new effect; historical NOT_COMMITTED does not authorize retry; historical UNKNOWN stays UNKNOWN; every state resolves to a call id and Receipt.
12. **One shared execution kernel with an explicit legacy adapter (P1-04).** Extract the governed state machine from `ExecutionContext` into a private `ExecutionKernel` plus `PredicateEngine`. Introduce the adapter-neutral `CallPlan` (`input_schema`/`output_schema`/`evidence_guarantees` may be `None` only for the legacy adapter), `EvidenceBinding`, and `PredicateEvaluation` carrying `on_fail`/`on_unknown`. The legacy adapter maps `SkillContract.capabilities` to `CallPlan`, `Check` to a run-local synthetic `PredicateContract`, `goal_checks` to the unified Goal gate, `failure_routes` to `CallPlan.failure_routes`, `on_fail`/`on_unknown` to the evaluation, and observation/evidence-map postconditions to `EvidenceBinding`. Kernel `begin_node`/`end_node` own the Node trace for both adapters. No adapter may copy `_block`, `_advance`, `_record_mutation`, `_valid_prior_mutation`, `_verify_ref`, `_goal_failure_reason` or `_finish`.
13. **Evidence quantity and verification (P1-05).** Retain lazy verification. The 15 Host-returned `EvidenceRef` descriptors are raw per-call references, stored in `RunResult.calls` and never called verified. Exactly two `VerifiedEvidence` records are produced by the two Predicate Evidence slots (NAS Decode and Goal SM context), each carrying `call_id`, `predicate_id` and `revision`. The two counts are asserted separately; raw descriptors are never counted as verified; no cross-call, cross-Run or stale reuse is allowed; an unavailable Goal Evidence blocks the Goal and the Run.
14. **Phase gates (P1-06).** Two independent phases. **Phase A - independent Python-native v0.1** (kernel, AST pipeline, SchemaRegistry, Node Runtime, Fake Host, MAS Create internal acceptance, Linux/Windows tests) requires only design closure, ADR 0004 acceptance and explicit maintainer authorization; it does NOT depend on ca-agent-next #197 or YAML E2E. **Phase B - external integration** (ca-agent-next integration, YAML E2E, real Owner/Provider, real OpenAMSM/5GC) remains separately gated and authorized. The older wait-for-#197 rule is explicitly superseded; a Phase A Fake Host PASS is not an E2E PASS.
15. **JSON Schema and refinement contract (P2-01, P2-02).** Pin JSON Schema 2020-12 with `jsonschema>=4.23,<5` (`Draft202012Validator`) and a `referencing>=0.35,<1` registry built only from `SchemaRegistry` entries; remote retrieval raises. `oneOf`/`anyOf`/`allOf` use library semantics; `format` is annotation-only; RFC 8785 canonical JSON uses `rfc8785>=0.1.4,<0.2`. Fixture Schemas may only refine canonical Schemas, using the explicit per-keyword refinement table; `PROVEN` is required and `UNPROVABLE`/`REJECTED` fail binding. The implementation PR adds these dependencies; this design PR does not change `pyproject.toml`.
16. **Predicate implementation identity (P2-03).** A mandatory `EvaluatorIdentity` (package, module, qualname, distribution version, source SHA-256, binding Schema digest) is part of `PredicateContract` and of `PredicateRegistry.snapshot_digest()`, which flows into `contract_id` and `module_id`. A changed evaluator with an unchanged ID cannot keep the same contract identity.
17. **Dedupe and Observation revision (P2-04).** Choose the legacy behavior (decision A): a mutation dispatch attempt advances the revision once before Host dispatch and is not rolled back by a later `dispatched=False`; goal passes remain cleared. Both adapters implement this one rule, and a conformance test pins it.
18. **Interpreter identity (P2-05).** `GRAMMAR_VERSION = "python-native-v0.1"`; supported CPython 3.11 (CI gate), 3.12 and 3.13; `interpreter_tag` participates in `module_id` and `exec_image_digest`. No compiled or registered artifact is serialized or cached, so cross-process or cross-version reuse is impossible by construction; the implementation PR tightens `requires-python` to `>=3.11,<3.14`.
19. **Host-private artifact fixture (P2-08).** NAS Decode receives raw N1 through a deterministic Fake Host private slot keyed by `(invocation.id, capability_id, callable_id)`, backed by a committed `artifacts/n1_sm.bin` and its SHA-256 in the fixture lock. Private material never appears in Skill arguments, request, call records, digests, diagnostics or logs.
20. **PR #15 disposition (P2-09).** PR #15 remains an unchanged OPEN / Draft prototype but is NOT the v0.1 normative contract and NOT a merge target. Its `entry=True`, `bind=`, `BaseException` transfer and raw-module entrypoint MUST NOT be reused for v0.1. After ADR 0004 acceptance and before or with a v0.1 implementation PR, the maintainer must make one explicit follow-on disposition: close PR #15 as superseded historical prototype evidence, or keep it labeled non-mergeable historical evidence. It must not remain an equally mergeable implementation of the same public authoring API.

The complete authoring signatures, lifecycle, AST grammar, Schema rules, per-call state table, kernel transition/ownership tables, fixture pins and test acceptance criteria are specified in `docs/design/python-native-skill-authoring-v0.1.md`. The Finding Closure Matrix is in its Section 17.1.

## Relationship to earlier decisions

- ADR 0001 remains the accepted baseline for the original `run_procedure` prototype until this amendment is accepted. This proposal does not change `main` and does not silently amend ADR 0001.
- ADR 0003 remains attached to the PR #15 prototype history. PR #15 remains OPEN / Draft and is not modified, closed, merged or automatically reused by this proposal.
- If ADR 0004 is accepted, PR #16 becomes the normative v0.1 authoring design for the next implementation slice. That supersedes only the conflicting authoring conventions for future Node-mode work; it does not invalidate PR #15's prototype evidence.
- The existing `run_procedure` prototype is not migrated or removed here. No compatibility adapter or dual authoring syntax is part of v0.1. The shared kernel extraction is an internal refactor of both paths, not a public compatibility layer.
- This ADR does not modify ca-skills #105, the current YAML E2E, ca-agent-next, CA-SL 1.6.0, the Compiler `/2` contract or any Owner package.

## Phase gates and authorization

**Phase A - independent Python-native v0.1.** After this design closes review and the maintainer accepts ADR 0004, the maintainer may authorize the independent implementation in this repository: shared kernel extraction, AST pipeline, SchemaRegistry, Node Runtime, Fake Host, MAS Create internal acceptance and Linux/Windows tests. Phase A does not require ca-agent-next #197, YAML E2E, ca-agent-next integration, a real Owner/Provider, OpenAMSM or a 5GC.

**Phase B - external integration.** ca-agent-next integration, YAML E2E integration, real Owner/Provider packages and real OpenAMSM/5GC/UE verification remain separately gated, separately authorized and out of scope for this ADR. A passing Phase A Fake Host suite is not a Phase B result.

The following remain not authorized by this ADR: merging PR #16, marking it Ready, accepting this ADR by its author, releasing or tagging, modifying PR #15, ca-skills #105, ca-agent-next or the YAML E2E.

## Consequences

- Python remains the visible authoring language, but the accepted syntax is a closed subset validated before execution, then compiled and registered without importing the module.
- Static analysis and lowering are required for Node discovery, result capture, CFG construction, binding-level dominance, status refinement and Schema-aware diagnostics.
- Registration creates callables from verified code objects and a frozen namespace; no module-level code, decorator, import, annotation or default can execute author code before validation.
- The control-transfer guarantee is defined by AST lowering to return tokens plus a grammar that excludes cleanup/exception interception constructs.
- Predicate aliases and Schema locations are explicit contract boundaries; inline schemas stay inline and are never given invented canonical identities.
- Fixture-only Schemas and Predicate bindings are permitted only in a dedicated fixture namespace and only as proven refinements; they cannot replace published contracts.
- Current and prior mutation states are distinct; a never-dispatched call cannot be represented as a current mutation or as current `NOT_COMMITTED`, and historical evidence cannot be laundered into a current effect.
- Host remains the sole authority for mutation reconciliation. A verified current or prior NOT_COMMITTED outcome does not authorize an automatic retry.
- Evidence is retained raw and verified lazily; the number of verified records is the number of Predicate Evidence slots, not the number of Host descriptors.
- AST validation and resource limits are not a security sandbox. Only trusted Skill source may execute in-process; untrusted generated code requires a separate OS/process isolation design.
- The shared-kernel extraction changes internal structure while preserving legacy governed behavior; conformance tests prove that no second state machine was introduced.
- MAS Create is a Fake Host acceptance fixture only. It is not Runtime business logic, real Owner/Provider integration, or current YAML E2E evidence.

## Acceptance before implementation

- Independent implementation-feasibility and cross-artifact integration reviews of this second revision find no unresolved P1 in the design, and the maintainer explicitly accepts ADR 0004.
- The exact public signatures, construction-guarded artifacts, code-object/`FunctionType` registration mechanism, per-call state table, `SchemaLocation`/refinement rules, kernel ownership and transition table are unambiguous and internally consistent.
- Immediate transfer, exception/context-manager rejection, binding-level dominance, status-sensitive output availability and AST tamper detection are testable and unambiguous.
- Predicate alias binding, evaluator identity, Evidence counts (15 raw, 2 verified) and Receipt/Commit Proof verification are explicit.
- The phase split (Phase A independent, Phase B external) is reflected consistently in the design, this ADR, `docs/architecture.md` and Issue #13, with the older #197 prerequisite explicitly superseded.
- MAS Create artifact pins, the private N1 fixture contract, the exact request/argument/output/state baseline and the fixture-local materialization gate are independently checked.
- PR #15 disposition is recorded and its incompatible API is excluded from the v0.1 implementation target.
- No Runtime implementation begins until the design is accepted and the maintainer authorizes Phase A.
