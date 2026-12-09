# Python-native Skill Authoring v0.1 — Design Proposal

**Status:** Draft design proposal  
**Repository:** `odango-chan/ca-runtime-next`  
**Tracking:** Issue #13  
**Scope:** Independent Python Runtime; no dependency on the current YAML E2E

## 1. Decision summary

This proposal defines a deliberately small authoring surface for deterministic Python Procedures:

- `@node` declares a node.
- `ctx.input` exposes the input object under its canonical Schema.
- `ctx.use(CAPABILITY, ...)` invokes one declared Capability and returns a typed call result.
- `ctx.precondition(PREDICATE, ...)` and `ctx.postcondition(PREDICATE, ...)` evaluate contract-backed predicates.
- Ordinary Python `if / elif / else` expresses branching.
- `ctx.next(target)` transfers control immediately to another node.
- `ctx.succeed()`, `ctx.fail(...)`, `ctx.unknown(...)`, and `ctx.stop(...)` terminate the Procedure with distinct terminal outcomes.
- A reference such as `create_context.context.session_keys` expresses a data dependency on a named result produced by an earlier node.

The authoring surface does **not** require `@procedure`, `@check`, a separate Graph DSL, `goto()`, `return`, `ctx.result()`, or an explicit per-call evidence map.

This is a design proposal, not an implementation claim. The current Runtime's Receipt, Evidence, CommitState, Host, and Reconcile semantics remain authoritative and must not be weakened by this authoring layer.

## 2. Relationship to Issue #13 and stage boundary

Issue #13 originally deferred Python-native work until the CA-SL 1.6.0 YAML E2E milestone and asked that the Python project remain independent. This proposal resumes design in this repository without changing that boundary:

- Do not edit or depend on `ca-skills #105` or its YAML artifacts.
- Do not migrate the current YAML E2E to Python.
- Do not introduce MAS-specific business logic into Runtime.
- Use the MAS Create Procedure only as an external authoring/acceptance fixture.
- Do not change the current Runtime's evidence, receipt, reconciliation, replay, or mutation guarantees as part of syntax work.

Issue #13's earlier preference to preserve `@procedure` and `@check` is explicitly reopened for design review. This proposal recommends removing both from the author-facing surface: the Procedure is the module-level collection of nodes, and predicates are typed contract references invoked through the execution context. This is a proposed change, not a silently assumed existing decision.

## 3. Author-facing syntax

### 3.1 Node declaration and entry discovery

A node is a top-level function decorated with `@node`:

```python
from ca_runtime import node
from contract import C, P

@node
def admit_request(ctx):
    verdict = ctx.precondition(
        P.PDU_ESTABLISH_REQUEST_ADMITTED,
        supi=ctx.input.supi,
    )

    if verdict.is_fail:
        ctx.next(failed)
    elif verdict.is_unknown:
        ctx.next(unresolved)
    else:
        ctx.next(decode_n1)

@node
def decode_n1(ctx):
    decoded = ctx.use(C.PROTOCOL_NAS_5GSM_DECODE)
    if decoded.call_status.is_unknown:
        ctx.next(unresolved)
    ctx.next(confirm_context)

@node
def confirm_context(ctx):
    ctx.succeed()

@node
def failed(ctx):
    ctx.fail("BUSINESS_PRECONDITION_FAILED")

@node
def unresolved(ctx):
    ctx.unknown("EVIDENCE_OR_OUTCOME_UNKNOWN")
```

The module contains one Procedure. The entry node is inferred as the unique node with no incoming control-flow edges. Zero or multiple entry nodes are static errors. An explicit entry declaration can be reconsidered only if real use cases require it; it is not part of v0.1.

All node functions must be top-level, have exactly one context parameter, and be decorated exactly once. Nested node definitions, dynamic node registration, and computed targets are rejected.

### 3.2 Capability calls and typed results

`ctx.use()` is the single author-facing invocation API for both READ and MUTATION Capabilities. The authoritative Capability Contract determines effect, input/output Schema, evidence guarantees, receipt requirements, and allowed outcomes. Authors must not infer effect from a method name.

`ctx.use()` returns a typed `UseResult`:

- `call_status`: Runtime/Host invocation status, distinct from business fields returned by the Capability.
- Output fields: exposed directly according to the Capability output Schema.
- Receipt / commit evidence: retained by the Runtime and available only through the documented typed evidence surface.
- Provider business status remains a separate output field.

For example, a successful READ call can return a business result whose `status == "UNAVAILABLE"`. That is not the same as a failed Runtime call. Static types and predicate evaluation must preserve this distinction.

No second author-maintained argument Schema is introduced. Parameter names and types are derived from the canonical Capability Contract and referenced Schema. Unknown, missing, wrongly typed, or undeclared arguments fail before dispatch.

### 3.3 Predicate calls

Preconditions and postconditions are references to the canonical Predicate/Assurance contract:

```python
verdict = ctx.postcondition(
    P.PDU_ESTABLISH_SUBSCRIPTION_VALID,
    result=validation,
)
```

The Predicate Contract declares the required evidence and input bindings. Runtime validates the supplied values against that contract and derives the Evidence binding; authors do not repeat guarantee identifiers in a handwritten evidence map.

A predicate result has three-valued semantics: PASS, FAIL, UNKNOWN. UNKNOWN must never be coerced to PASS or treated as a normal negative business fact.

### 3.4 Branching and immediate control transfer

Use ordinary Python `if / elif / else`:

```python
if verdict.is_fail:
    ctx.next(failed)
elif verdict.is_unknown:
    ctx.next(unresolved)
else:
    ctx.next(create_context)
```

`ctx.next(target)` is a terminal operation for the current node. It transfers control to the target node immediately. No subsequent statement in the current node may execute.

The same rule applies to terminal operations `ctx.succeed()`, `ctx.fail()`, `ctx.unknown()`, and `ctx.stop()`. Their return type is `NoReturn` in generated type information.

Implementation recommendation: these methods raise a private control-transfer signal caught only at the Node Runner boundary. The signal is an implementation mechanism, not an author-facing exception. The authoring subset must disallow broad exception handlers that could intercept or suppress it. The Runner must reject invalid targets and terminal-state misuse.

This is a control-flow transfer, not a Python `return`, and not a transfer to the next textual function in the file.

### 3.5 Named result bindings and cross-node references

A result assigned from `ctx.use()` is addressable by its node and local assignment name:

```python
@node
def create_context(ctx):
    context = ctx.use(C.MAS_SC_CONTEXT_CREATE, ...)
    ctx.next(register_uecm)

@node
def register_uecm(ctx):
    registration = ctx.use(
        C.MAS_SC_UECM_REGISTER,
        sessionKeys=create_context.context.session_keys,
    )
```

The reference shape is:

`<node_name>.<assignment_name>.<output_schema_field>`

There is no implicit `.output` wrapper. There is no array-index-based binding convention. Runtime values must conform to the output Schema before they can be referenced.

The assignment name is part of the Procedure's stable dataflow interface. Reassigning a result variable, shadowing it, mutating a prior result, or referencing a field not declared by the output Schema is rejected in v0.1.

## 4. Static analysis and execution model

### 4.1 AST is the source of metadata, not a security sandbox

The initial implementation should retain trusted Python execution as defined by the existing Runtime architecture, with a strict AST validator/metadata extractor in front of it.

The AST pass derives:

- Node declarations and unique entry.
- Calls to `ctx.use`, preconditions, and postconditions.
- Assignment names for result capture.
- `ctx.next` edges and terminal edges.
- Branch conditions and control-flow joins.
- Node-to-node data dependencies.
- Capability and Predicate references.
- Static type and Schema constraints.

An AST allowlist is not an OS/process security boundary. Generated or third-party code must not be described as sandboxed merely because the AST is validated. Only trusted Skill source may be executed in the initial model. Any later untrusted-code execution requires a separately designed isolation boundary.

### 4.2 Result capture

Python does not provide a reliable general-purpose way to inspect a function's local variables after execution. The implementation must not depend on `locals()` snapshots.

Recommended implementation: an AST transformation rewrites each accepted assignment from `ctx.use()` into an equivalent single-evaluation form that also records the named result in the Node execution frame. Conceptually:

```python
context = ctx.use(C.MAS_SC_CONTEXT_CREATE, ...)
```

becomes an internal form equivalent to:

```python
context = ctx._capture("context", ctx.use(C.MAS_SC_CONTEXT_CREATE, ...))
```

The helper is internal and unavailable as an author API. Evaluation order and single invocation must be preserved. Capture occurs only after a call returns a valid structured result; an unknown/failed dispatch must not fabricate an output binding.

### 4.3 Control-flow and dataflow validation

The static analyzer must build a control-flow graph from explicit `ctx.next()` and terminal operations, including branch conditions.

A referenced producer node must dominate the consuming node: every path from the entry to the consumer must pass through the producer. A value produced only on one side of a conditional cannot be referenced unconditionally after the branch. v0.1 rejects ambiguous optional bindings rather than silently injecting null or stale values.

The analyzer must also reject:

- Duplicate node names or duplicate result names in one node.
- Missing or ambiguous entry nodes.
- Missing node targets and dynamic `ctx.next` targets.
- Unreachable nodes.
- Cycles unless a separately reviewed bounded-loop design is added.
- A non-terminal path that falls off the end of a node.
- Use of a result before its producer is available.
- A cross-node field absent from the producer's output Schema.
- A Capability call with invalid arguments or a Predicate with invalid bindings.
- A path that reaches success without satisfying the declared Goal postcondition.

### 4.4 IDE support

The same contract metadata and AST model should generate:

- `.pyi` declarations for `ctx`, Capability references, Predicate references, and Node result references.
- Pylance/Pyright-compatible field completion and diagnostics.
- A control-flow graph for the preview.
- A data-dependency graph for cross-node references.
- Diagnostics that point to the source expression and identify the violated Schema/contract rule.

No hand-maintained duplicate graph file is introduced. The Python source remains authoritative.

## 5. Outcome and safety semantics

The authoring layer must preserve the Runtime's existing state machine. At minimum:

| Condition | Procedure outcome | Required behavior |
|---|---|---|
| Goal postcondition PASS | SUCCEEDED | Complete only with required Evidence |
| Explicit business failure | FAILED | Stop; preserve completed effects |
| Proven NOT_COMMITTED | FAILED or explicit safe branch | Preserve Receipt; no implicit retry |
| DENIED | SAFE_STOPPED | Do not continue mutation path |
| OUTCOME_UNKNOWN | UNRESOLVED | Reconcile the exact original operation |
| Predicate UNKNOWN | UNRESOLVED | Never coerce to PASS |
| Host/evidence lookup unavailable | UNRESOLVED | Do not infer commit or no-commit |

The exact public enum names must be reconciled with the existing Runtime types during implementation. This document does not authorize renaming or weakening existing Receipt, CommitState, Evidence, replay, or Reconcile semantics.

A node-level failure after prior committed mutations must not imply rollback. The Runtime must preserve receipts and evidence for already completed operations.

## 6. MAS Create as an external acceptance fixture

Use the established MAS 1.6.0 Create Procedure as a syntax/Runtime fixture only. It is not a new Runtime dependency and must not be copied into Runtime business logic.

The fixture has 16 sequential nodes:

1. Admit request
2. Decode N1
3. Validate subscription
4. Secondary authentication
5. Create SM context
6. Register UECM
7. Create initial SM policy
8. Decide UP anchor
9. Allocate UE address
10. Update SM policy
11. Create charging
12. Create UP session
13. Signal access network
14. Activate forwarding
15. Emit establishment events
16. Confirm final context

The fixture exercises 13 Owner MUTATION calls and two Provider READ calls. The initial admission step is a Predicate/precondition; the final context confirmation is a Provider READ. Capability identifiers and field names must be loaded from the pinned, reviewed Contract/Schema artifacts at test time, not guessed from friendly names in this document.

The N1 Decode result must materially participate in the business decision. At minimum the fixture validates protocol, decode status, message type, lifecycle, direction, qualification, and PSI correlation. SBI remains the source for DNN and S-NSSAI where those are not supplied by the relevant NAS message. Runtime call status must not be confused with NAS business status.

The fixture must include failure and unknown paths for both READ and MUTATION calls, plus a successful Create path.

## 7. Fake Host integration acceptance

Implement a deterministic Fake Host that conforms to the same Host/Capability interface as the real Runtime. It must not bypass the Runtime by calling MAS HTTP endpoints directly.

Required scenarios:

1. **Happy path:** all 16 nodes execute in the expected order; 15 Capability invocations are observed; final Goal is PASS; every required Receipt/Evidence record is present.
2. **Immediate transfer:** place a side-effecting sentinel statement after `ctx.next()`; prove it is never executed.
3. **Result capture:** a `ctx.use()` call executes exactly once and the assigned result is available to later nodes under the declared name.
4. **Schema rejection:** missing/extra/wrongly typed Capability arguments fail before Host dispatch.
5. **Branch dominance:** reject a consumer that references a result produced only on one mutually exclusive branch.
6. **READ distinction:** a successful Provider READ returning business status UNAVAILABLE remains a successful call and is interpreted by its Predicate.
7. **Mutation committed:** Owner Receipt plus Commit Proof produces COMMITTED according to existing Runtime rules.
8. **Mutation unknown:** missing, mismatched, or unavailable evidence remains OUTCOME_UNKNOWN and enters UNRESOLVED.
9. **Reconcile:** reconcile the exact original operation; never issue a new mutation as a retry.
10. **Denied / proven not committed:** preserve the existing safe-stop and no-side-effect guarantees.
11. **Replay:** durable replay produces zero additional mutation.
12. **Negative graph tests:** missing entry, multiple entries, unreachable node, missing target, cycle, fall-through, and invalid result reference all fail closed.

The Fake Host must assert invocation count, order, input payloads, result payloads, receipts, evidence, final state, and mutation count. A passing syntax test alone is not E2E acceptance.

## 8. Implementation sequence

Keep implementation small and independently reviewable:

- **A. Authoring contract:** finalize public types, decorator behavior, context method signatures, and terminal outcome names.
- **B. Node assembly:** discover decorated nodes, infer unique entry, validate graph shape.
- **C. `ctx.next` control transfer:** implement immediate transfer and terminal outcomes; prove post-transfer statements are unreachable at runtime.
- **D. `ctx.use` result capture:** AST rewrite/capture, output Schema validation, exactly-once dispatch.
- **E. Cross-node references:** Node result namespace, dominance checks, `.pyi` generation.
- **F. Predicate/Evidence binding:** bind predicate requirements from canonical contracts without handwritten evidence maps.
- **G. Fake Host MAS Create:** execute happy and negative paths through the actual Runtime.
- **H. Independent review:** first review the implementation against this design; then perform a separate integration review against the existing Runtime guarantees.

Do not combine all stages into a large unreviewable change. Do not merge or release until the user separately authorizes it.

## 9. Non-goals

- No YAML compatibility layer or automatic migration.
- No modification to the current YAML E2E or `ca-skills #105`.
- No MAS business logic in Runtime.
- No Decision Model, Capability Plan, or Procedure generator.
- No unrestricted Python execution or claim of sandbox security.
- No automatic retry of unknown mutations.
- No rollback fiction for already committed effects.
- No second source of truth for Schemas, Capability contracts, Predicates, or graph definitions.

## 10. Open design questions for review

1. Should the public terminal API use `ctx.unknown()` or a name aligned exactly to the existing Runtime state enum?
2. Should result references be exposed directly as `node.result.field`, or through a read-only `node.outputs.result.field` namespace? This proposal recommends direct references to avoid a redundant wrapper.
3. Which expression forms are allowed in branch conditions? v0.1 should start with literals, names, attribute reads, comparisons, boolean operators, and membership tests; calls and comprehensions should be rejected unless explicitly approved.
4. Are bounded loops required by any real deterministic Procedure? If not, reject cycles in v0.1.
5. Should `ctx.precondition/postcondition` return a Verdict object with named properties, rather than string enums? This proposal recommends named properties to avoid stringly typed branching.

These questions must be resolved before the implementation API is frozen.
