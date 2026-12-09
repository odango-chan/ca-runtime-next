# ADR 0004: Python-native Runtime v0.1 (independent Runtime)

- **Status:** Proposed in PR #16; not accepted until independent design review. Third revision with post-review corrections, still OPEN / Draft.
- **Date:** 2026-12-09 (third revision; corrected after the independent review rounds on heads `2793c18c` and `bf58a2f`; original proposal 2026-12-09)
- **Scope:** A new, independent Python-native Runtime for ca-runtime-next 0.x
- **Supersedes if accepted:** Nothing in the existing YAML Runtime. An accepted ADR 0004 authorizes a new package and execution path; it does not amend ADR 0001's YAML Runtime or remove any of its guarantees.
- **Does not change:** `main`, ADR 0001, ADR 0002, ADR 0003, PR #15, ca-skills #105, ca-agent-next, CA-SL 1.6.0, the Compiler `/2` contract, Owner MAS 1.6.0 or the current YAML E2E

## Context

This repository currently contains the YAML/`run_procedure` Runtime (`ca_runtime`) and an isolated Draft prototype (PR #15) with a different Node authoring contract.

PR #16 proposes a new Python-native Runtime v0.1. Two earlier design revisions tried to make the new authoring surface coexist with the existing YAML Runtime through a shared execution kernel, a legacy adapter, a legacy `CallResult` bridge and legacy `Check` calling conventions. The project owner has now fixed the architecture principle:

> **Python-native Runtime v0.1 is an independent new Runtime. It does not preserve backward compatibility.**

This third revision applies that decision. All legacy adapter, shared-kernel extraction and compatibility requirements are withdrawn from the design. The new Runtime has its own package (`ca_runtime_native`), its own model types, its own `HostPort` protocol, its own `ExecutionKernel` and its own `PredicateEngine`; the existing YAML Runtime is untouched.

The revision also closes the four P1 findings and the P2 clarifications of the two independent reviews at PR #16 head `ae34ab3`: dropped capture/Predicate-site metadata, contradictory opcode-verifier scope, incompatible Predicate evaluator calling conventions, missing call-output storage, schema-valued `additionalProperties` refinement, architecture Evidence wording, NAS PDU Session Type mapping, module docstring handling and invalid Predicate-result semantics.

The two independent reviews of head `2793c18c` found (a) the Node-image verifier rejecting the mandated transfer/terminal lowering, (b) an evidence-slot validation ambiguity and clarification items. A second independent review round on head `bf58a2f` then found (c) a success-terminal/`finish` protocol contradiction, (d) an unsatisfiable absolute `sys.modules` assertion, and further clarifications. The current head fixes all of them and updates Issue #13 accordingly.

This ADR remains documentation-only: no Runtime implementation, no Fake Host acceptance pass, no merge, no Ready transition, no APPROVE and no design freeze.

## Decision proposed

For Python-native Runtime v0.1:

1. **Independence.** v0.1 is a new Runtime in a new package. It does not import, wrap, extend, refactor, adapt or test-for-compatibility the existing `ca_runtime` YAML Runtime. No YAML Skill, YAML artifact, Compiler artifact or earlier `procedure.py` contract is consumed. No dual syntax, migration path or future-compatibility hook exists.
2. **Authoring surface.** Top-level `@node` functions; the unique entry is inferred from the validated graph (`@node(entry=True)` is not used); Nodes are collected from the AST, never by importing the module. `ctx.use(C.CAPABILITY, **keyword_arguments)` is the only Capability API; the result is captured from one simple assignment and no `bind=` argument exists. `ctx.precondition`/`ctx.postcondition` use canonical `PredicateRef` values from an immutable registry. `ctx.next()` and terminals are the only transfer/termination forms.
3. **Source pipeline.** A Skill is loaded as source bytes (`SkillSource` with SHA-256 identity), parsed, validated, lowered, registered and only then executed. No Python module is imported and no module body runs. `lower_skill` deep-copies and digest-checks the validated AST, applies only deterministic rewrites, strips the optional module docstring, compiles with `compile()` (no execution), extracts one `CodeType` per Node, verifies the image and records the artifact identity. `register_skill` creates one `types.FunctionType` per Node with a fresh private globals dict containing only `__name__`, `__doc__`, `__package__`, an empty `__builtins__` and immutable canonical slots. Annotations, defaults and decorators are rejected/stripped before compilation.
4. **Two image verifiers and ctx-method transfer lowering (P1-08).** `ctx.next()` and terminal calls lower to private `ctx` methods (`return ctx._next(<target>)`, `return ctx._terminal(<code>, <reason>)`), not to global token classes; the token objects are returned values only and are never referenced by lowered code. A `ModuleImageVerifier` validates only the module container's exact compiler-generated shape (`RESUME`; per Node `LOAD_CONST <code> MAKE_FUNCTION 0 STORE_NAME <name>`; `LOAD_CONST None RETURN_VALUE`), its names and constants, and never executes it; nested code objects belong only to that container. A `NodeCodeVerifier` validates each extracted callable against the CPython 3.11 opcode allowlist (including `UNARY_POSITIVE`), name/operand allowlists, forward-only jumps, forbidden opcodes, zero nested `CodeType`s and calls targeting exactly the lowered private `ctx` methods. v0.1 supports exactly CPython 3.11; the first exact-tag check happens before parsing and every pipeline stage re-checks it, with `INTERPRETER_MISMATCH` on any other interpreter.
5. **Predicate evaluation (P1-09).** `PredicateEvaluator = Callable[[Mapping[str, object]], Verdict]` is the only evaluator contract. `PredicateContract.phase` and `bindings_schema` are mandatory. The evaluator is invoked with exactly one immutable Mapping. Evidence slots are validated in two stages: argument shape (exact Capability, OK status and guarantee), then the producing call's whole immutable `output_snapshot` is validated against the slot `value_schema` and substituted into the Mapping before `bindings_schema` validation; `binding_type` is typing-only and never a runtime gate. There is no `LegacyCheckAdapter`, no Observation positional mode, no Evidence-Map keyword mode and no nullable legacy contract variant.
6. **Capture and Predicate-site metadata (P1-07).** `LoweredSkillModule` carries dense, complete `LoweredCapture` and `LoweredPredicateSite` tables in addition to the validated definitions; lowered code passes numeric ids that are exact table indices. `register_skill` resolves every id to the exact canonical `CapabilityBinding` (by `(capability_id, callable_id)`) or `PredicateBinding`+contract (by `predicate_id`, phase and `contract_digest`) and stores `RegisteredCapture`/`RegisteredPredicateSite` in `RegisteredSkill`. Runtime resolution is by table index; no source-order inference or bytecode scanning is permitted. The tables participate in the execution-image and namespace digests.
7. **Unique call output (P1-10).** `CallRecord` owns exactly one immutable, Schema-validated `output_snapshot` plus `output_digest`. `UseResult.output`, every business-field read, cross-Node capture and Predicate Evidence binding all read that snapshot through `kernel.call_record(call_id)`; the capture store holds only `capture_id -> call_id`. There is no second output store and no legacy `CallResult` translation. v0.1 requires object-root Capability output Schemas.
8. **One native kernel.** The new Runtime has exactly one `ExecutionKernel` and one `PredicateEngine`, used only by the Node Runtime. The kernel owns call identity, dispatch, current/prior mutation state, Receipt/Commit Proof verification, Evidence verification, goal revision, action budget, blocker priority, Goal gate and terminal outcome. There is no adapter-neutral `CallPlan`, no `failure_routes`, no `on_fail`/`on_unknown` route and no legacy conformance requirement.
9. **Predicate result mapping.** A returned `Verdict.PASS` is PASS; `Verdict.FAIL` is FAIL → `FAILED`; `Verdict.UNKNOWN` is UNKNOWN → `UNRESOLVED`; an exception is UNKNOWN/`CHECK_EXCEPTION` → `UNRESOLVED`; any non-`Verdict` return is `INVALID_CHECK_RESULT` → `FAILED` with no verdict. Routes do not exist, so no invalid result or exception can be softened into a business branch.
10. **Evidence.** Host-returned `EvidenceRef` descriptors are raw per-call references; verification is lazy and produces `VerifiedEvidence` only for the Predicate Evidence slots. The MAS Create fixture expects 15 raw descriptors and 2 verified records. Raw counts are never described as verified evidence.
11. **Schema boundary.** JSON Schema 2020-12 only, `jsonschema>=4.23,<5` with a `referencing` registry built only from `SchemaRegistry` entries, no remote retrieval, `format` annotation-only and RFC 8785 canonical JSON. Inline owner/provider schemas are `SchemaLocation(root, pointer)`, never invented `SchemaRef`s. Fixture schemas may only be proven refinements; `PROVEN` is required and unknown keywords fail closed. The native dependencies are added as a native-only optional extra so the existing distribution's default install contract does not change.
12. **Schema-valued `additionalProperties`.** A new fixture property is allowed only when the base admits additional property names and the base `additionalProperties` permits it: `true`/absent → any narrower schema; Schema → the new property's Schema must refine that Schema; `false` → rejected. Accepted and rejected tests are mandatory.
13. **Host boundary.** Host ownership of authorization, dispatch accounting including internal Reconcile reads, Owner proof, Receipt creation and Reconcile is unchanged in substance; the protocol is the native Runtime's own `HostPort`.
14. **Phase gates.** Two independent phases. **Phase A - independent Python-native v0.1** (native kernel and Predicate engine, AST pipeline, SchemaRegistry, Node Runtime, Fake Host, MAS Create internal acceptance, Linux/Windows tests) requires only design closure, ADR 0004 acceptance and explicit maintainer authorization; it does NOT depend on ca-agent-next #197 or YAML E2E. **Phase B - external integration** (ca-agent-next integration, YAML E2E, real Owner/Provider, real OpenAMSM/5GC) remains separately gated and authorized. A Phase A Fake Host PASS is not an E2E PASS.
15. **Fixture Host-private N1 artifact.** NAS Decode receives raw N1 through a deterministic Fake Host private slot keyed by `(invocation.id, capability_id, callable_id)`, backed by a committed `artifacts/n1_sm.bin` and its SHA-256 in the fixture lock. The fixture slot label `n1_sm` is an explicit fixture-local alias of the pinned catalog slot `n1Message` (private argument pointer `/n1_sm`), recorded in the fixture lock. Private material never appears in Skill arguments, the request, call records, digests, diagnostics or logs.
16. **NAS PDU Session Type mapping.** The fixture Predicate's request-enum → decoded-integer mapping is an explicit business invariant using 3GPP TS 24.501 (value `1` = IPv4), not a property proven by the pinned JSON Schema. A request of `IPV4` with any decoded value other than `1` is rejected before the first Owner mutation.
17. **Module docstring.** Validation accepts an optional module docstring; lowering strips it; the compiled module image contains only Node FunctionDefs; `tree_digest` covers the docstring and `lowered_tree_digest` covers the stripped tree; a retained docstring is `MODULE_IMAGE_INVALID`.
18. **PR #15.** PR #15 is a separate prototype. It is not the v0.1 normative contract, not a merge target and not a v0.1 dependency; its later disposition is outside this design and MUST NOT block Phase A.

The complete authoring signatures, lifecycle, AST grammar, Schema rules, per-call state table, kernel transition/ownership tables, fixture pins and test acceptance criteria are specified in `docs/design/python-native-skill-authoring-v0.1.md`. The reorganized Finding Closure Matrix is in its Section 17.1. The native model types and `HostPort` protocol are defined in design Section 9.1.1; the compiled fixture image is itself an acceptance corpus for both image verifiers.

## Relationship to earlier decisions

- ADR 0001 remains the accepted baseline for the existing YAML `run_procedure` Runtime. This ADR does not change it and does not share an execution kernel with it.
- ADR 0002 (repository tooling) is unaffected.
- ADR 0003 remains attached to PR #15's prototype history. PR #15 remains OPEN / Draft and is not modified, closed, merged or reused by this proposal.
- If ADR 0004 is accepted, it authorizes the new independent Runtime only. It does not supersede the YAML Runtime, its tests or its guarantees.
- There is no compatibility adapter, migration script, dual authoring syntax or deprecation path in this ADR.
- This ADR does not modify ca-skills #105, the current YAML E2E, ca-agent-next, CA-SL 1.6.0, the Compiler `/2` contract or any Owner package.

## Phase gates and authorization

**Phase A - independent Python-native v0.1.** After this design closes review and the maintainer accepts ADR 0004, the maintainer may authorize the independent implementation in this repository: native package, kernel and Predicate engine, AST pipeline, SchemaRegistry, Node Runtime, Fake Host, MAS Create internal acceptance and Linux/Windows tests. Phase A does not require ca-agent-next #197, YAML E2E, ca-agent-next integration, a real Owner/Provider, OpenAMSM or a 5GC.

**Phase B - external integration.** ca-agent-next integration, YAML E2E integration, real Owner/Provider packages and real OpenAMSM/5GC/UE verification remain separately gated, separately authorized and out of scope for this ADR. A passing Phase A Fake Host suite is not a Phase B result.

The following remain not authorized by this ADR: merging PR #16, marking it Ready, accepting this ADR by its author, releasing or tagging, modifying PR #15, ca-skills #105, ca-agent-next or the YAML E2E.

## Consequences

- The repository will contain two separate Runtimes: the existing YAML/`run_procedure` Runtime and the new Python-native Runtime. They share domain vocabulary, not code, state or tests.
- The new Runtime requires static analysis and lowering for Node discovery, result capture, CFG construction, binding-level dominance, status refinement and Schema-aware diagnostics.
- Registration creates callables from verified code objects and a frozen namespace; no module-level code, decorator, import, annotation or default can execute author code before validation.
- The control-transfer guarantee is defined by AST lowering to return tokens plus a grammar that excludes cleanup/exception interception constructs.
- Capture and Predicate-site ids are explicit artifact tables resolved at registration; the runtime never infers binding identity from source order or bytecode.
- Each call has one immutable output snapshot; all consumers read the same value and digest.
- Predicate evaluators have exactly one calling convention, one result contract and one error mapping; routing is ordinary source control flow.
- Image verification is version-pinned: CPython 3.11 only in v0.1. A future interpreter minor requires a new design revision and verifier table.
- Fixture-only Schemas and Predicate bindings are permitted only in a dedicated fixture namespace and only as proven refinements; they cannot replace published contracts.
- Current and prior mutation states are distinct; a never-dispatched call cannot be represented as a current mutation or as current `NOT_COMMITTED`, and historical evidence cannot be laundered into a current effect.
- Host remains the sole authority for mutation reconciliation. A verified current or prior NOT_COMMITTED outcome does not authorize an automatic retry.
- AST validation and resource limits are not a security sandbox. Only trusted Skill source may execute in-process; untrusted generated code requires a separate OS/process isolation design.
- MAS Create is a Fake Host acceptance fixture only. It is not Runtime business logic, real Owner/Provider integration, or current YAML E2E evidence.

## Acceptance before implementation

- Independent implementation-feasibility and cross-artifact integration reviews of this third revision find no unresolved P1 in the design, and the maintainer explicitly accepts ADR 0004.
- The exact authoring signatures, construction-guarded artifacts, two-verifier registration mechanism, capture/site tables, per-call state table, `SchemaLocation`/refinement rules, unique output snapshot and native kernel interface are unambiguous and internally consistent.
- Immediate transfer, exception/context-manager rejection, binding-level dominance, status-sensitive output availability and AST tamper detection are testable and unambiguous.
- Predicate binding, evaluator identity, one-Mapping evaluator contract, invalid-result semantics, Evidence counts (15 raw, 2 verified) and Receipt/Commit Proof verification are explicit.
- The phase split (Phase A independent, Phase B external) is reflected consistently in the design, this ADR, `docs/architecture.md` and Issue #13, with the older #197 prerequisite explicitly superseded.
- MAS Create artifact pins, the NAS PDU Session Type mapping, the private N1 fixture contract, the exact request/argument/output/state baseline and the fixture-local materialization gate are independently checked.
- The independence statement is reviewed: no legacy adapter, shared kernel, compatibility test or future-compatibility interface remains in the design.
- No Runtime implementation begins until the design is accepted and the maintainer authorizes Phase A.
