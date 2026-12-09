# Python-native Skill Authoring v0.1 — Design Proposal

**Status:** Revised Draft design candidate; API freeze is pending independent review  
**Repository:** odango-chan/ca-runtime-next  
**Tracking:** Issue #13 / PR #16  
**Scope:** Independent Python-native Runtime; no dependency on the current YAML E2E

## 1. Decision summary

v0.1 uses a small, statically analyzable Python subset. Python remains the authoring syntax; the Runtime validates and lowers that subset before trusted execution.

The frozen candidate surface is:

- Top-level `@node` functions. The unique entry is inferred from the validated control-flow graph; `@node(entry=True)` is not part of v0.1.
- `ctx.input` exposes the Invocation request under its canonical Schema.
- `ctx.use(C.CAPABILITY, keyword=value, ...)` is the only Capability invocation API for READ and MUTATION.
- The result is captured from its simple assignment name by the AST pass. Authors do not provide `bind=`.
- `ctx.precondition(P.PREDICATE, ...)` and `ctx.postcondition(P.PREDICATE, ...)` use canonical Predicate references.
- Ordinary Python `if / elif / else` expresses branches.
- `ctx.next(node_name)` is an immediate, terminal control transfer for the current Node.
- `ctx.succeed()`, `ctx.fail(reason)`, `ctx.unknown(reason)` and `ctx.stop()` terminate the Run.
- Cross-Node results use a read-only reference such as `create_context.context.session_keys`.

The v0.1 authoring API does not expose `@procedure`, `@check`, explicit `bind=`, a separate Graph DSL, `goto()`, author-written `return`, a handwritten Evidence map, or dynamic Node registration.

This document is a design candidate, not a Runtime implementation claim. Existing Receipt, Evidence, CommitState, Host, action-budget, replay and Reconcile guarantees remain authoritative.

## 2. Relationship to Issue #13, PR #15 and existing ADRs

### 2.1 Explicit resolution of the competing proposals

Issue #13 originally asked to preserve the `@procedure` / `@node` / `@check` model unless design review changed it. PR #15 then delivered an isolated implementation experiment using:

- `@node(entry=True)`;
- explicit `ctx.use(..., bind="name")`;
- run-scoped `node_name.bind_name.field` references;
- a no-AST / no-static-Graph-IR boundary.

PR #16 proposes a different authoring contract. The two contracts must not be treated as interchangeable.

For the v0.1 design candidate, **PR #16 is the proposed normative authoring contract**:

| Concern | PR #16 v0.1 candidate | PR #15 prototype |
|---|---|---|
| Entry | Infer unique zero-in-degree Node | `@node(entry=True)` |
| Result binding | AST captures simple assignment | Explicit `bind="name"` |
| Static analysis | AST + CFG + binding dataflow | Executed trace only |
| Predicate | Canonical `PredicateRef` registry | Existing `@check` callable |
| Transfer | AST-lowered terminal return token | Private exception signal |
| Status | Design candidate only | Separate executable prototype |

PR #15 remains OPEN / Draft as an independently useful prototype and evidence of existing Runtime behavior. It is **not** the authoring API freeze target for v0.1. Do not merge it, close it, rebase it, or copy its implementation into #16 as part of this design revision. If #16 is accepted, its authoring contract supersedes the conflicting PR #15 conventions for the next implementation slice; that does not retroactively invalidate the prototype.

ADR 0001 remains the accepted baseline for the original prototype. The proposed ADR 0004 in this PR records the requested v0.1 amendment. It does not silently change `main` or mark the amendment accepted before review. ADR 0003 in PR #15 remains historical/prototype-specific and is not modified.

The existing `run_procedure` prototype is not migrated or removed by this design-only PR. The new Node-mode contract is specified independently; no compatibility adapter or dual authoring syntax is required for v0.1.

### 2.2 Scope boundary

- Independent work in ca-runtime-next only.
- No edit to or dependency on ca-skills #105.
- No binding to the current YAML E2E, its acceptance scripts, or its release sequence.
- No MAS business logic in Runtime core.
- MAS Create is an external authoring and Fake Host acceptance fixture only.
- No change to existing Receipt, Evidence, CommitState, replay, authorization or Reconcile guarantees.
- This PR remains documentation/design only: no Runtime implementation or passing integration test is claimed.

## 3. Author-facing API

### 3.1 Minimal example

The example shows the public shape. C and P are namespaces of canonical references supplied by the bound Skill contract; they are not locally redefined Schemas. The C/P names below are the Python aliases exported by the test contract module; their exact fixture Predicate IDs and binding contracts are fixed in Section 9.1.

~~~python
from ca_runtime import CallStatus, Verdict, node
from contract import C, P


@node
def admit_request(ctx):
    verdict = ctx.precondition(
        P.MAS_CREATE_REQUEST_ADMITTED,
        request=ctx.input,
    )
    if verdict is Verdict.FAIL:
        ctx.next(failed)
    elif verdict is Verdict.UNKNOWN:
        ctx.next(unresolved)
    else:
        ctx.next(decode_n1)


@node
def decode_n1(ctx):
    decoded = ctx.use(C.PROTOCOL_NAS_5GSM_DECODE)

    if decoded.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    elif decoded.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    elif decoded.call_status is not CallStatus.OK:
        ctx.next(failed)

    verdict = ctx.postcondition(
        P.NAS_5GSM_CREATE_REQUEST_QUALIFIED,
        request=ctx.input,
        decoded=decoded,
    )
    if verdict is Verdict.PASS:
        ctx.next(validate_subscription)
    elif verdict is Verdict.FAIL:
        ctx.next(failed)
    else:
        ctx.next(unresolved)


@node
def validate_subscription(ctx):
    validation = ctx.use(
        C.MAS_SC_VALIDATE_SUBSCRIPTION,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
    )
    if validation.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    elif validation.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    elif validation.call_status is not CallStatus.OK:
        ctx.next(failed)

    ctx.next(create_context)


@node
def create_context(ctx):
    context = ctx.use(
        C.MAS_SC_CREATE_SM_CONTEXT,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        dnn=ctx.input.dnn,
        sNssai=ctx.input.sNssai,
    )
    if context.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    elif context.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    elif context.call_status is not CallStatus.OK:
        ctx.next(failed)

    ctx.next(register_uecm)


@node
def register_uecm(ctx):
    registration = ctx.use(
        C.MAS_SC_REGISTER_UECM,
        ue_identity=ctx.input.supi,
        psi=ctx.input.pduSessionId,
        sessionKeys=create_context.context.session_keys,
    )
    if registration.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    elif registration.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    elif registration.call_status is not CallStatus.OK:
        ctx.next(failed)

    ctx.next(confirm_context)


@node
def confirm_context(ctx):
    context = ctx.use(
        C.MAS_CONTEXT_READ,
        supi=ctx.input.supi,
        pduSessionId=ctx.input.pduSessionId,
        contextKind="sc",
    )
    if context.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    elif context.call_status is CallStatus.DENIED:
        ctx.next(safe_stopped)
    elif context.call_status is not CallStatus.OK:
        ctx.next(failed)

    verdict = ctx.postcondition(
        P.MAS_SM_CONTEXT_ESTABLISHED,
        context=context,
    )
    if verdict is Verdict.PASS:
        ctx.succeed()
    elif verdict is Verdict.FAIL:
        ctx.next(failed)
    else:
        ctx.next(unresolved)


@node
def failed(ctx):
    ctx.fail("MAS_CREATE_FAILED")


@node
def unresolved(ctx):
    ctx.unknown("MAS_CREATE_UNRESOLVED")


@node
def safe_stopped(ctx):
    ctx.stop()
~~~

The complete MAS fixture is specified in Section 9; this abbreviated example is not a replacement for its acceptance assertions.

### 3.2 Public signatures and types

The v0.1 author-facing signatures are fixed as follows:

| API | Signature | Meaning |
|---|---|---|
| Node | `@node def name(ctx): ...` | Declare one top-level Node |
| Capability | `ctx.use(capability, **keyword_arguments) -> UseResult` | Invoke one canonical READ or MUTATION Capability |
| Precondition | `ctx.precondition(predicate, **bindings) -> Verdict` | Evaluate an input/admission Predicate |
| Postcondition | `ctx.postcondition(predicate, **bindings) -> Verdict` | Evaluate a Predicate using declared bindings and verified Evidence |
| Transfer | `ctx.next(target) -> NoReturn` | Transfer to one statically declared Node |
| Success | `ctx.succeed() -> NoReturn` | Attempt Goal-gated successful termination |
| Failure | `ctx.fail(reason) -> NoReturn` | Terminate as FAILED |
| Unknown | `ctx.unknown(reason) -> NoReturn` | Terminate as UNRESOLVED |
| Safe stop | `ctx.stop() -> NoReturn` | Terminate as SAFE_STOPPED when a safe-stop blocker exists |

The framework types retain their existing names and values:

- `CallStatus`: `OK`, `FAILED`, `DENIED`, `OUTCOME_UNKNOWN`.
- `CommitState`: `COMMITTED`, `NOT_COMMITTED`, `OUTCOME_UNKNOWN`.
- `Verdict`: `PASS`, `FAIL`, `UNKNOWN`.
- `RunStatus`: `SUCCEEDED`, `FAILED`, `SAFE_STOPPED`, `UNRESOLVED`.

There are no convenience properties such as `verdict.is_fail` or `call_status.is_unknown` in v0.1. Authors compare the canonical enum members directly, for example `verdict is Verdict.FAIL` and `result.call_status is CallStatus.OUTCOME_UNKNOWN`.

`UseResult` exposes:

- `call_status`: the Runtime/Host invocation status;
- `commit_state`: the verified mutation state for MUTATION calls, or `None` for READ calls;
- output fields directly, as declared by the Capability output Schema.

The Runtime metadata names `call_status` and `commit_state` are reserved and cannot also be declared as business output fields. Output values are immutable/read-only to Skill code. Output fields are accessible only after the corresponding call is known `OK`; a failed or unresolved call does not fabricate a business output object.

C resolves to the exact canonical Capability references bound in the Skill contract. P resolves to immutable Predicate references in the canonical Predicate registry. Unknown, duplicate, stale or noncanonical references fail before dispatch/evaluation.

### 3.3 Predicate contract, registry and evidence binding

`PredicateRef` is a typed immutable identifier, not an executable function supplied by arbitrary Procedure source. P resolves names to these references.

The Node-mode contract types are fixed for v0.1:

~~~python
@dataclass(frozen=True)
class PredicateRef:
    predicate_id: str


class PredicatePhase(StrEnum):
    PRECONDITION = "PRECONDITION"
    POSTCONDITION = "POSTCONDITION"


PredicateEvaluator = Callable[[Mapping[str, object]], Verdict]


@dataclass(frozen=True)
class PredicateEvidenceSlot:
    name: str
    capability: Capability
    guarantee: str


@dataclass(frozen=True)
class PredicateContract:
    ref: PredicateRef
    phase: PredicatePhase
    bindings_schema: SchemaRef
    evidence_slots: tuple[PredicateEvidenceSlot, ...]
    evaluator: PredicateEvaluator


class PredicateRegistry(Protocol):
    def resolve(self, ref: PredicateRef) -> PredicateContract: ...


@dataclass(frozen=True)
class NodeSkillContract:
    event_type: str
    request_schema: SchemaRef | None
    capabilities: tuple[Capability, ...]
    predicate_registry: PredicateRegistry
    goal_predicates: tuple[PredicateRef, ...]
    max_actions: int | None
~~~

SchemaRef is an immutable reference into the canonical Schema registry, not an inline or locally redefined Schema. PredicateEvaluator is a trusted pure callable with the signature shown in the type table below. It must return exactly one `Verdict`; `bool`, `None`, another value or an exception is invalid and fails closed. It may not dispatch Capabilities, access the network/filesystem, or perform Reconcile. The registry is immutable for the lifetime of a Run.

| Type | Required members | Rule |
|---|---|---|
| `PredicateEvidenceSlot` | `name`, canonical `capability`, `guarantee` | Names one required Evidence input and its exact producing Capability/guarantee |
| `PredicateContract` | `ref`, `phase`, `bindings_schema`, `evidence_slots`, `evaluator` | Immutable definition of one canonical Predicate |
| `PredicateRegistry` | `resolve(ref: PredicateRef) -> PredicateContract` | Immutable registry; rejects unknown or duplicate references |
| `NodeSkillContract` | `event_type`, `request_schema`, `capabilities`, `predicate_registry`, `goal_predicates`, `max_actions` | Contract bound to the new Node-mode API |
| `PredicateEvaluator` | `(validated_bindings: Mapping[str, object]) -> Verdict` | Trusted pure evaluator supplied by the bound contract package, not by Procedure source |

`PredicateContract.phase` is exactly `PRECONDITION` or `POSTCONDITION`. A PRECONDITION has no Evidence slots and validates its named bindings against its canonical bindings Schema. A POSTCONDITION declares every required Evidence slot and validates the supplied names/types against its canonical bindings Schema. A Predicate bindings Schema may refine a deliberately generic nested object from a Capability output without replacing that Capability's published output Schema. Such refinement must itself resolve through a canonical SchemaRef or an explicitly pinned fixture-only Predicate Schema; absent that refinement, nested properties are not statically readable.

For `ctx.precondition(predicate, **bindings)`, the reference must resolve to a PRECONDITION contract. Runtime validates the named input bindings and invokes the trusted pure evaluator. It does not manufacture Evidence.

For `ctx.postcondition(predicate, **bindings)`, the reference must resolve to a POSTCONDITION contract. Every required Evidence slot must be supplied exactly once by a named `UseResult` binding; extra or missing bindings are rejected. Each UseResult must be from the exact canonical Capability named by that slot, have `call_status is CallStatus.OK`, carry the required guarantee, and pass HostPort Evidence provenance/freshness verification. Runtime derives the Evidence binding and validated value map from those results before invoking the evaluator. Skill authors do not pass a handwritten `evidence={...}` map or guarantee identifier.

`NodeSkillContract.goal_predicates` is a tuple of unique `PredicateRef` values. Every listed reference must resolve to a POSTCONDITION contract. `ctx.succeed()` is accepted only when every declared Goal Predicate has a current PASS in the latest valid Observation epoch and all existing Runtime success gates pass. An Operation or a later Observation invalidates stale Goal PASS exactly as the current Runtime contract requires.

The new Node-mode API uses `NodeSkillContract`, not the existing prototype's `SkillContract.goal_checks`. The existing `run_procedure` prototype and its contract are not migrated or removed by this design-only PR; there is no adapter between the two contract types and no `@check` authoring surface in Node-mode v0.1. This keeps the competing prototype's implementation isolated without leaving the new API ambiguous.

### 3.4 Runtime binding entrypoint

The Node-mode binding entrypoint is:

~~~python
run_nodes(
    skill_module,
    *,
    host: HostPort,
    invocation: Invocation,
    contract: NodeSkillContract,
    installed_capabilities: tuple[Capability, ...],
) -> RunResult
~~~

`contract.capabilities` and `installed_capabilities` must contain the exact same canonical Capability object references for every Skill-facing Capability. The Host-selected PredicateRegistry is immutable for the Run and resolves every P reference. The module is validated before the first Node is invoked.

## 4. Node discovery and control-flow semantics

### 4.1 Entry and graph rules

- Every Node is a top-level function decorated exactly once with `@node`.
- Each Node has exactly one positional parameter named `ctx`; defaults, variadic arguments and keyword-only parameters are rejected.
- Node names are unique within the Skill module.
- All `ctx.next()` targets must be direct references to Nodes declared in that same module.
- The entry Node is the unique Node with zero incoming control-flow edges in the validated graph.
- Zero or multiple entry Nodes are static errors. There is no `entry=True` override in v0.1.
- Every Node must be reachable from the entry.
- The graph is acyclic in v0.1. Loops, recursion and cycles are rejected; no implicit retry loop exists.
- Every reachable path through a Node must end in `ctx.next()` or one terminal operation. Falling off the end is a static error; the Runtime also fails closed if it occurs.

The analyzer derives edges from every branch of each `if / elif / else` and from statically resolved `ctx.next()` calls. It does not infer edges from textual function order.

### 4.2 Immediate transfer: no exception signal

`ctx.next()` and terminal calls are language intrinsics, not ordinary callback methods. The AST lowerer recognizes them only as standalone expression statements and rewrites them to an explicit private return token from the current Node:

- `ctx.next(target)` lowers to a private Node-transfer return token;
- `ctx.succeed()`, `ctx.fail(...)`, `ctx.unknown(...)` and `ctx.stop()` lower to private terminal return tokens;
- the Node Runner receives and interprets the token; the target Node starts only after the current Node function has returned.

The implementation must **not** use a `BaseException`-derived transfer signal for the v0.1 contract. This avoids interception by `except BaseException` and avoids relying on exception unwinding for ordinary transfer.

The source grammar additionally rejects all constructs that can run cleanup or suppress a transfer during unwinding or return:

- `try`, `except`, `finally` and `except*`;
- `with` and `async with`;
- async functions, `await`, generators and `yield`;
- arbitrary helper calls or nested functions that could hide transfer interception.

Node-authored `return` is forbidden. Only the AST lowerer may insert the internal return token. `ctx.next()` must be a direct standalone statement with one statically known Node target; it cannot be stored, returned, passed as an argument, or used inside an expression.

This is the enforceable v0.1 guarantee: for every accepted source program, a transfer is lowered to a function return, and the accepted grammar contains no `finally`, context manager, exception handler, helper callback or other author construct that can intercept or override it. AST validation is still not a security sandbox; only trusted Skill source may execute.

### 4.3 Terminal behavior

- `ctx.succeed()` returns a terminal success token only if no blocker exists and the Goal/Evidence gates pass. Otherwise the Runtime returns the existing failure or unresolved outcome.
- `ctx.fail(reason)` terminates as `RunStatus.FAILED`; prior committed effects and their Receipts remain recorded.
- `ctx.unknown(reason)` terminates as `RunStatus.UNRESOLVED`. It is an outcome marker only; it does not call Reconcile, retry an operation, or dispatch a new mutation.
- `ctx.stop()` terminates as `RunStatus.SAFE_STOPPED` only when the Runtime has a safe-stop blocker such as a verified DENIED result. Calling it without such a blocker fails closed as `STOP_WITHOUT_BLOCKER`.

An unresolved path may route to a dedicated terminal Node for a stable reason code, but that Node may not issue another Capability call. The AST validator checks this property and the Runtime enforces it dynamically.

## 5. AST capture, binding and dataflow

### 5.1 Assignment capture

The only accepted Capability-result binding form is one simple assignment whose right-hand side is one direct `ctx.use()` call:

~~~python
context = ctx.use(C.MAS_SC_CREATE_SM_CONTEXT, ...)
~~~

The AST lowerer rewrites it to an internal single-evaluation capture equivalent to:

~~~python
context = ctx._capture("context", ctx.use(C.MAS_SC_CREATE_SM_CONTEXT, ...))
~~~

The internal helper is not an author API. The call is evaluated exactly once. Capture records the returned `UseResult` in the current Run under `(node_name, assignment_name)`. It does not capture `locals()`, inspect stack frames, or persist outputs between Runs.

A failed or unresolved call may still have a `UseResult` binding so the author can inspect `call_status` and `commit_state`; it does not have business output fields. The binding is never populated with fabricated or stale data.

The assignment target must be one simple local name. Reassignment, destructuring, tuple unpacking, chained assignment, aliasing, deletion, shadowing and duplicate binding names are rejected.

### 5.2 Cross-Node output namespace

Each decorated Node symbol resolves, during an active Run, to a read-only output namespace backed by that Run's binding store. Therefore:

~~~python
create_context.context.session_keys
~~~

means the `UseResult` named `context` captured while Node `create_context` executed, followed by the declared output field `session_keys`.

The namespace is not a mutable module global. Access outside the active Run, before the producer has executed, after the Run has closed, or to an unavailable binding raises a binding error. Values are defensive/read-only views; mutating a prior Node's output is forbidden.

The `.pyi` generator describes each Node's captured result names and each result's output Schema. It does not invent fields or duplicate Schema definitions.

### 5.3 Binding-level dominance

Node-level dominance alone is insufficient. The analyzer must prove dominance for the exact assignment site that creates each binding.

For every local or cross-Node reference:

1. Identify the exact assignment statement that creates the binding.
2. Build a statement-level CFG for the Node body and a combined inter-Node CFG for the Skill.
3. Prove that the assignment site dominates the read: every path from the entry to that read executes that exact assignment first.
4. At every branch join, all incoming paths must carry the same available binding definition. A binding created on only one side of a branch is unavailable after the join.
5. Reject multiple definitions, reassignment, aliasing and branch-dependent definitions of the same binding.
6. Validate the referenced field against the producer Capability's canonical output Schema. For an open/generic nested object, a nested field is readable only when a canonical Predicate bindings Schema or more-specific SchemaRef refines that object; otherwise reject the field access.

This rejects the following even though `create` as a Node may dominate `consume`:

~~~python
@node
def create(ctx):
    if ctx.input.create_token:
        token = ctx.use(C.CREATE_TOKEN)
        ctx.next(consume)
    else:
        ctx.next(consume)


@node
def consume(ctx):
    use(create.token.value)
~~~

The assignment to `token`, not merely the Node `create`, must dominate the reference.

### 5.4 Status-sensitive output availability

A `UseResult` binding is available for reading framework metadata immediately after the call returns. Business output fields are available only on paths where the analyzer proves `call_status is CallStatus.OK`.

The v0.1 analyzer recognizes direct identity/equality guards against canonical `CallStatus` members in `if / elif / else` branches. A path that does not prove `OK` cannot read business output fields. If the analyzer cannot prove the refinement, it rejects the reference. Runtime performs the same check at dereference time as a fail-closed backstop.

For mutation results, `commit_state` is framework metadata and may be inspected independently of business output availability. A `COMMITTED` state is not by itself proof that an unrelated Goal Predicate passed.

## 6. Canonical Capability and Schema rules

- `ctx.use()` accepts one canonical Capability reference from C and explicit keyword arguments only.
- No positional arguments, `*args`, `**kwargs`, dynamic Capability lookup or computed Capability IDs.
- Capability effect (READ or MUTATION), input/output Schema, Callable binding, required Evidence guarantees, Receipt policy and allowed outcomes come only from the canonical bound Capability contract.
- Input arguments are validated against the canonical input Schema before Host dispatch. Missing, extra, wrongly typed or undeclared arguments fail closed without dispatch.
- Host validates the result Schema and Owner proof before Runtime makes the `UseResult` available.
- Cross-Node field references are statically validated against the exact output Schema. Unknown fields fail before execution.
- Runtime metadata fields (`call_status`, `commit_state`) are reserved and cannot collide with business output properties.
- The NAS Decode Provider READ receives raw N1 material through the Host's private artifact slot. The raw bytes are not a Skill-authored Capability argument and are not exposed to the LLM or Procedure source.
- No second Schema language, hand-maintained input/output model, or parallel Capability registry is introduced.

## 7. Outcome, UNKNOWN and Reconcile ownership

The Runtime state machine remains the source of truth. The Host remains the authority for authorization, dispatch accounting, Owner proof verification, Receipt binding and Reconcile. Skill code cannot perform Reconcile itself.

Any non-OK `CallStatus` or non-PASS `Verdict` sets a Run blocker. After a blocker, Runtime rejects every further Capability dispatch in that Run. The only permitted continuation is a direct transfer to a terminal outcome Node; it cannot perform another READ or MUTATION. This applies equally to FAILED, DENIED, verified NOT_COMMITTED and OUTCOME_UNKNOWN outcomes.

| Host/Predicate result | UseResult / Verdict | Run behavior |
|---|---|---|
| READ succeeds; business output says `UNAVAILABLE` | `CallStatus.OK`; business status remains `UNAVAILABLE` | Predicate evaluates the business fact; Runtime does not rewrite it as a call failure |
| MUTATION has verified Receipt + Commit Proof | `CallStatus.OK`, `CommitState.COMMITTED` | Continue only after required Evidence is verified |
| Original MUTATION is verified NOT_COMMITTED | `CallStatus.FAILED`, `CommitState.NOT_COMMITTED` | Preserve the original Receipt; no automatic retry in this Run |
| Original MUTATION remains unresolved after Host Reconcile | `CallStatus.OUTCOME_UNKNOWN`, `CommitState.OUTCOME_UNKNOWN` | Run becomes `UNRESOLVED`; no subsequent mutation is dispatched |
| Dispatch is denied before any effect | `CallStatus.DENIED` | Run becomes `SAFE_STOPPED`; no mutation is dispatched |
| Predicate returns UNKNOWN | `Verdict.UNKNOWN` | Run becomes `UNRESOLVED`; never coerce to PASS |
| Evidence or proof is missing, mismatched, stale or unverifiable | `OUTCOME_UNKNOWN` / `UNKNOWN` | Preserve uncertainty; do not infer failure, commit or no-commit |

The Host reconciles the exact original operation and Receipt. A verified COMMITTED result may be accepted as the outcome of that original operation. A verified NOT_COMMITTED result does **not** authorize an automatic retry. Any retry requires a new, explicitly requested and re-authorized Invocation with a new linked Receipt. If Host Reconcile remains unresolved, the Skill cannot retry or dispatch a substitute mutation.

`ctx.unknown(reason)` does not initiate Reconcile and does not authorize a retry. It only records the terminal `UNRESOLVED` outcome after the Host/Runtime boundary has established uncertainty. The Runtime preserves all earlier committed Receipts and never implies rollback of completed effects.

## 8. AST v0.1 grammar: allow and deny

The validator uses a closed allowlist. Any AST node not listed below is rejected with a source-located diagnostic before the Skill is invoked.

| Area | Allowed in v0.1 | Rejected in v0.1 |
|---|---|---|
| Module | Optional module docstring; approved imports; top-level `@node` functions | Executable module statements, classes, nested definitions, dynamic registration |
| Imports | `from ca_runtime import node, CallStatus, CommitState, Verdict`; `from contract import C, P` | All other imports, wildcard imports, import aliases, imports inside Nodes, `__import__` |
| Functions | Top-level `@node`; exactly one `ctx` positional parameter | Other decorators, stacked decorators, defaults, `*args`, `**kwargs`, nested functions, lambdas |
| Assignment | One simple name target; direct `ctx.use`, `ctx.precondition`, `ctx.postcondition` result assignment; one assignment per name | Chained assignment, reassignment, augmented assignment, destructuring, aliasing, `del`, `global`, `nonlocal`, walrus |
| Statements | Assignment, expression statement for an approved `ctx` intrinsic, `if / elif / else` | `return`, `raise`, `assert`, `pass`, `break`, `continue`, `try`, `except`, `finally`, `with`, loops, `match`, async, `yield` |
| Expressions | Constants; local names; approved public attributes; literal-key mapping subscripts; tuple/list/dict literals; arithmetic; comparisons; boolean operators; unary `not`, `+`, `-` | Comprehensions, generators, lambda, all f-strings, dynamic attribute access, slices, reflection, arbitrary object construction |
| Calls | Direct `ctx.use`, `ctx.precondition`, `ctx.postcondition`, `ctx.next`, `ctx.succeed`, `ctx.fail`, `ctx.unknown`, `ctx.stop` | Arbitrary function/method calls, callbacks, decorators at runtime, `getattr`, `setattr`, `vars`, `locals`, `globals`, `eval`, `exec`, `compile`, `open`, subprocess, network and filesystem APIs |
| Control targets | Direct Node symbol declared in the same module | String targets, computed targets, aliases, imported Nodes, runtime registration |
| Data references | Local names and `node_name.binding.schema_field` validated against Schema | Missing binding, non-dominating binding, unknown field, writes to Node outputs |

Additional exact rules:

- `ctx.use()` arguments are keyword-only and statically named; no unpacking.
- `ctx.next()` and terminal operations are direct standalone statements only.
- `ctx.next()` target is a direct Node name, not a string or expression.
- `ctx.use()` result assignment is one direct call to one simple name.
- Predicate and Capability references are direct attributes of C and P; no dynamic indexing.
- Mapping subscripts use a literal string or integer key only.
- Calls in branch conditions are rejected. Branch conditions use already-bound values and pure operators.
- Node-authored `return` is rejected; internal returns exist only in lowered code.
- Any attempt to intercept transfer with exception handling or a context manager is rejected before execution.

The v0.1 parser also enforces bounded source complexity before execution: maximum source size 128 KiB, maximum 10,000 AST nodes, maximum AST depth 64 and maximum 128 declared Nodes. The acyclic Node graph bounds Node transitions; the existing Host action budget bounds Capability calls and Host-started Reconcile reads. These are resource limits for the trusted prototype, not an isolation boundary or proof against hostile Python objects.

AST validation is not a security sandbox. v0.1 executes only trusted, reviewed Skill source. Untrusted or arbitrary LLM-generated Python must not execute in-process; that requires a separately designed OS/process isolation boundary.

## 9. MAS Create acceptance fixture and immutable inputs

### 9.1 Fixture boundary and artifact pins

The fixture is a deterministic authoring/Runtime acceptance case. It does not import or execute the current YAML E2E, modify ca-skills #105, call live MAS HTTP endpoints, or claim real 5GC integration.

The baseline inputs are pinned as follows:

| Source | Immutable identity | Use and qualification |
|---|---|---|
| Owner MAS contract package | `env-openamsm` tag `owner-mas-1.6.0`; source commit `989e064cc02d4851d1e334a226bbcfd37524d5a3`; publication digest `sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b`; ZIP SHA256 `a4d5272b8a71ca673293eb837834d588465cb5b6a7e8279da5f4f2a68a99d027`; `contracts/mas/v1_6_0/capability-contracts.yaml` Git blob `0eed9565c0de77f2b99bac1ff2940c7a72aa43a6` | Published Owner 1.6.0 package; 22 public Capability/Callable pairs; the pinned CapabilityContracts file is the exact source for the 13 Owner IDs and Callable mapping, Receipt, proof and Evidence guarantees |
| Provider catalog snapshot | `ca-client-tools` commit `5ba1f490b2364f0216937b9ab78cc8b0400f506f`; `contracts/provider-bindings/v3/provider-bindings.yaml`, Git blob `59ec5aa56fd1623008f566912e40296460efe55e` | Pinned source snapshot of Provider catalog v3; candidate/private catalog, not a claim that Provider 3.0.0 has been released |
| NAS Decode output Schema | Same Provider commit; `contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json`, Git blob `743c09ca12f4bb6c5024f205fd0f1b266aab914a` | Exact typed Decode output consumed by the fixture |
| MAS Context query Schema | Same Provider commit; `contracts/provider-bindings/v3/schemas/mas-context-read-query.schema.yaml`, Git blob `de0a742fc9b5d69c206e8d42f72281d1dea9f902` | Exact Context READ query |
| MAS Context result Schema | Same Provider commit; `contracts/provider-bindings/v3/schemas/mas-context-result.schema.yaml`, Git blob `2f31385c263c97a107d10ad3375c090a5cccfa64` | Exact Context READ output |

The Owner release package digest is the immutable artifact identity. Provider v3 is pinned to a source commit and Git blob identities because the catalog is still a candidate/private source snapshot; the acceptance report must continue to call it a pinned source snapshot, not a released package. The closed/superseded ca-schemas PR #2 is not an input and must not be cited as a published Schema release.

The MAS Create Fake Host uses a deliberately small, test-only binding and Predicate registry. These are acceptance-fixture contracts, not claims that Provider v3 publishes CA Capability IDs or Evidence guarantees. These two Provider Capability IDs and Evidence guarantees are Host-side test bindings; Provider v3 publishes the backend Callable bindings and artifact slots, not a CapabilityContracts grant. The fixture must not describe these mappings as a published Provider Capability package.

| Fixture contract | Exact identity and behavior |
|---|---|
| Provider NAS Decode fixture Capability binding | Owner/provider ID `ca-client-tools.sbi`; fixture Capability ID `protocol.nas.5gsm.decode` → pinned Callable `ca-client-tools.codec.nas.5gsm.decode`, effect READ; fixture Host guarantee `nas.5gsm.decode-qualified` |
| Provider MAS Context READ fixture Capability binding | Owner/provider ID `ca-client-tools.sbi`; fixture Capability ID `openamsm.smf.mas.context.read` → pinned Callable `ca-client-tools.openamsm.smf.mas.context.read`, effect READ; fixture Host guarantee `mas.context-read` |
| `P.MAS_CREATE_REQUEST_ADMITTED` | Predicate ID `test.mas.pdu-session.create.request-admitted`; PRECONDITION; no Evidence slots; validates the fixture request Schema (SUPI, PSI, DNN, S-NSSAI and PDU Session Type) |
| `P.NAS_5GSM_CREATE_REQUEST_QUALIFIED` | Predicate ID `test.mas.nas-5gsm.create-request-qualified`; POSTCONDITION; Evidence slot `decoded` from the NAS Decode Capability with guarantee `nas.5gsm.decode-qualified`; bindings Schema references the pinned CreateRequest and NAS Decode output Schemas |
| `P.MAS_SM_CONTEXT_ESTABLISHED` | Predicate ID `test.mas.sm-context.established`; POSTCONDITION and the sole Goal Predicate; Evidence slot `context` from the MAS Context READ Capability with guarantee `mas.context-read`; bindings Schema references the pinned Provider result Schema plus a fixture-only SC-context projection Schema |

The NAS qualification Predicate returns PASS only when every field listed in Section 9.3 is valid and correlated with the Invocation. It returns FAIL for a known wrong message type/code, lifecycle, direction, EPD, PSI or PDU Session Type correlation, or an explicitly INVALID/DUPLICATE_IE result; it returns UNKNOWN for PARTIAL, unsupported or NOT_QUALIFIED results, UNKNOWN enum fields, incomplete qualification, extension risk, outstanding IE work, missing header/projection data, or unavailable evidence. The final SM-context Predicate returns PASS only for SC / AVAILABLE / ESTABLISHED, FAIL for a verified explicit non-established business state, and UNKNOWN when the projection or its Evidence is incomplete.

The Provider result Schema intentionally types `context` as a generic object. The fixture-only SC-context projection Schema refines that object for the Goal Predicate; it does not rewrite or replace the Provider output Schema. The request Schema, Provider Capability bindings, Predicate registry and SC-context projection Schema must be checked into the ca-runtime-next fixture and their exact commit/blob identities recorded in the fixture lock before acceptance is claimed. They may refine pinned Capability output objects but must not redefine published Capability Schemas.

At test setup, the fixture resolves Capability IDs, Callable IDs, Schema refs and Evidence guarantees from these exact pinned sources. It must fail if a pin changes or a required artifact cannot be resolved. Do not silently refresh to `main`, infer fields from a friendly name, or copy an unverified Schema into a second source of truth.

### 9.2 Exact Node and Capability order

The happy-path graph has exactly these 16 Nodes in this order. Capability IDs and Callable IDs are resolved from the pinned Owner package and Provider catalog above.

| # | Node | Effect | Capability ID | Callable ID |
|---:|---|---|---|---|
| 1 | `admit_request` | Predicate | — | — |
| 2 | `decode_n1` | Provider READ | `protocol.nas.5gsm.decode` | `ca-client-tools.codec.nas.5gsm.decode` |
| 3 | `validate_subscription` | Owner MUTATION | `mas.sc.subscription.validate` | `SC.VALIDATE_SUBSCRIPTION` |
| 4 | `secondary_auth` | Owner MUTATION | `mas.saa.secondary.auth` | `SAA.SECONDARY_AUTH` |
| 5 | `create_context` | Owner MUTATION | `mas.sc.context.create` | `SC.CREATE_SM_CONTEXT` |
| 6 | `register_uecm` | Owner MUTATION | `mas.sc.uecm.register` | `SC.REGISTER_UECM` |
| 7 | `create_policy` | Owner MUTATION | `mas.pa.sm.policy.create` | `PA.CREATE_SM_POLICY` |
| 8 | `decide_anchor` | Owner MUTATION | `mas.ups.anchor.decide` | `UPS.DECIDE_ANCHOR` |
| 9 | `allocate_address` | Owner MUTATION | `mas.iam.address.allocate` | `IAM.ALLOCATE_ADDRESS` |
| 10 | `update_policy` | Owner MUTATION | `mas.pa.sm.policy.update` | `PA.UPDATE_SM_POLICY` |
| 11 | `create_charging` | Owner MUTATION | `mas.ca.charging.create` | `CA.CREATE_CHARGING` |
| 12 | `create_user_plane` | Owner MUTATION | `mas.upn.up.session.create` | `UPN.CREATE_UP_SESSION` |
| 13 | `signal_access` | Owner MUTATION | `mas.ssm.ue.an.signal` | `SSM.SIGNAL_UE_AN` |
| 14 | `activate_forwarding` | Owner MUTATION | `mas.upn.up.session.modify` | `UPN.MODIFY_UP_SESSION` |
| 15 | `emit_events` | Owner MUTATION | `mas.se.establishment-event.record` | `SE.EMIT_EVENTS` |
| 16 | `confirm_context` | Provider READ | `openamsm.smf.mas.context.read` | `ca-client-tools.openamsm.smf.mas.context.read` |

The Owner Capability IDs and Callable IDs above are checked against the pinned Owner 1.6.0 CapabilityContracts file, not the older v1alpha4 declaration. In particular, the 1.6.0 public event Capability is `mas.se.establishment-event.record` bound to `SE.EMIT_EVENTS`; do not substitute the historical `mas.se.events.emit` identifier.

The happy path therefore has exactly 16 Node executions and 15 Capability calls: 13 Owner MUTATION calls and two Provider READ calls. It must finish with 13 verified COMMITTED mutation Receipts, 15 verified Evidence references and the final SM context Goal Predicate PASS. With no Host-started Reconcile reads on the happy path, the fixture's action count is 15.

### 9.3 N1 Decode must materially affect the flow

The Provider's family-level NAS 5GSM Decode READ receives raw N1 through the Host private material/artifact slot. The Procedure does not pass raw N1 as a user-authored argument. The Provider query Schema is intentionally empty; the private `n1_sm` material is Host-supplied.

For the Create request fixture, the Node must consume and validate the following fields from the pinned Decode output Schema:

- `protocol == NAS_5GSM`;
- `status == SUCCESS` (business Decode status, not Runtime CallStatus);
- `messageType == PDU_SESSION_ESTABLISHMENT_REQUEST` and `messageTypeCode == 193` (`0xC1`);
- `lifecycle == CREATE`;
- `direction == UE_TO_NETWORK`;
- `rawLength > 0`;
- `header.extendedProtocolDiscriminator == 46` (`0x2E`);
- `header.pduSessionIdentity` equals the Invocation's `pduSessionId`;
- `qualification.complete`, `qualified`, `rawPreserved`, `structuralParse`, `projectionValid`, `reencodeEligible` and `reencodeVerified` are all true;
- `qualification.extensionRisk` is false;
- `qualification.consumedBits == qualification.totalBits`;
- `qualification.ieToDo` is empty;
- `projection.pduSessionType` matches the canonical encoding of the requested PDU Session Type (the pinned fixture uses IPv4, encoded as 5GSM value `1`).

These fields are consumed by `P.NAS_5GSM_CREATE_REQUEST_QUALIFIED` before the first Owner mutation. The Node must call this Predicate with both `request=ctx.input` and `decoded=decoded`, then route PASS / FAIL / UNKNOWN distinctly. Capturing the Decode result or recording its Evidence without evaluating these values is not acceptance.

DNN and S-NSSAI remain sourced from the validated SBI/Invocation input because the UE's PDU Session Establishment Request does not supply those values. Do not fabricate them from NAS Decode output.

A successful Provider READ whose business output says `UNAVAILABLE` remains `CallStatus.OK`; the relevant Predicate interprets the business status. Runtime call status and protocol/business status are never conflated.

### 9.4 Fake Host assertions

The Fake Host must exercise the actual Node Runtime, not bypass it by calling MAS HTTP endpoints. The happy-path assertions are exact:

- Node names and order equal the 16-row sequence above;
- Capability IDs and order equal the 15-call sequence above;
- 13 mutation records are COMMITTED and each has the exact matching invocation, call, Owner and Capability Receipt;
- the Fake Host validates one synthetic Owner proof for each of the 13 mutation calls before returning COMMITTED; all 13 Receipt bindings match the exact Invocation, call, Owner and Capability; all 15 Evidence references are verified;
- every downstream Owner argument derived from an earlier Node result equals the expected value;
- N1 Decode qualification and PSI correlation are consumed before the first Owner mutation;
- final Context READ confirms `masId == SC` and `status == AVAILABLE`; the final Goal Predicate validates `context.lifecycle == ESTABLISHED` against its pinned SC-context projection Schema;
- final Goal Predicate is PASS;
- no real network dispatch, Owner/Provider process or 5GC E2E is claimed.

Required negative and boundary scenarios:

1. `ctx.next()` transfer: a test-only lowered Node with a sentinel after the transfer proves the sentinel is not executed; source validation separately rejects `try/finally`, `except BaseException` and a suppressing `with` manager.
2. Result capture executes one Capability call exactly once and exposes the same immutable result to later Nodes.
3. Reject a missing, extra or wrongly typed Capability argument before Host dispatch.
4. Reject a field absent from the pinned output Schema.
5. Reject direct access to nested fields of a generic Provider object unless a canonical Predicate bindings Schema explicitly refines them; the final SC-context lifecycle is checked by the bound Goal Predicate.
6. Reject a binding created only on one branch even when the producer Node dominates the consumer Node.
7. Reject output-field access unless the path proves `call_status is CallStatus.OK`.
8. Assert the N1 qualification Predicate's PASS / FAIL / UNKNOWN mapping against the pinned Decode output cases; all required Decode fields and PSI correlation must affect the verdict before any Owner mutation.
9. Treat READ business `UNAVAILABLE` as a successful call and let the Predicate decide its business meaning.
10. Reconcile COMMITTED: accept the exact original operation and Receipt; do not issue a second mutation.
11. Reconcile NOT_COMMITTED: preserve the Receipt and stop/fail safely; do not automatically retry.
12. Reconcile still UNKNOWN: return UNRESOLVED and prove that no subsequent mutation is dispatched.
13. Missing, mismatched or unavailable proof remains UNKNOWN, not a guessed failure or commit.
14. DENIED is pre-dispatch and safe-stopped.
15. Replay creates zero additional mutations.
16. Reject multiple entries, unreachable Nodes, missing targets, cycles, fall-through, duplicate bindings, invalid Predicate refs and invalid Schema references.

## 10. Implementation and review sequence

After the design API is accepted, implement in small independently reviewable increments:

1. **Node registration and graph assembly:** parse the closed module grammar, resolve Nodes, infer the unique entry and reject invalid graphs.
2. **Control-transfer lowering:** lower `ctx.next` and terminal calls to private return tokens; add the negative syntax and immediate-transfer tests before any Capability integration.
3. **Capability invocation:** implement `ctx.use` over the existing Host-governed READ/Observation and MUTATION/Operation paths.
4. **AST result capture:** add exactly-once assignment capture and output Schema validation.
5. **Cross-Node namespace and dataflow:** implement read-only Node result namespaces, binding-level dominance and status-sensitive availability.
6. **Predicate registry:** resolve canonical Predicate references and derive verified Evidence bindings without a handwritten evidence map.
7. **Fake Host MAS Create:** run the pinned 16-Node / 15-call acceptance fixture and all required negative paths.
8. **Independent implementation review:** compare implementation against this design.
9. **Independent integration review:** separately verify preservation of Host, Receipt, Evidence, action-budget, replay, Reconcile and Goal-success semantics.

Do not begin Runtime implementation until the design blockers are reviewed. Do not combine all stages into one large PR. No merge, Ready transition, release or Tag is authorized by this document.

## 11. Non-goals

- No YAML compatibility layer, migration or YAML E2E integration.
- No modification to ca-skills #105.
- No MAS-specific business logic in Runtime core.
- No Decision Model, Capability Plan or Procedure generator.
- No automatic retry of unknown or proven NOT_COMMITTED mutations.
- No rollback fiction for already committed effects.
- No second source of truth for Schemas, Capability contracts, Predicate contracts or graph definitions.
- No unrestricted Python execution and no claim that AST validation is a security sandbox.
- No dependency on the closed ca-schemas PR #2 or any unreleased Schema package.

## 12. v0.1 decisions closed by this proposal

| Question | v0.1 decision |
|---|---|
| Entry declaration | Infer the unique zero-in-degree Node; no `entry=True` |
| Procedure decorator | Not used in Node-mode v0.1 |
| Check decorator | Not used; use canonical Predicate references |
| Result binding | Infer from one simple `name = ctx.use(...)` assignment |
| Cross-Node namespace | Direct `node_name.binding.field`, read-only and Run-scoped |
| `ctx.next` implementation | AST-lowered private return token; no exception signal |
| Exception/context-manager syntax | Rejected |
| Call and business status | Distinct existing enums; compare canonical members |
| Predicate evaluator | Bound canonical Predicate registry; no ad-hoc Procedure evaluator |
| UNKNOWN and Reconcile | Host owns exact-operation Reconcile; no Skill retry |
| Branch syntax | `if / elif / else` with a closed expression allowlist |
| Loops and cycles | Rejected in v0.1 |
| Schema source | Canonical pinned Capability/Predicate contracts only |
| Security | Trusted Skill source only; AST validation is not sandboxing |

There are no remaining author-API choice questions in this proposal. Any later change to these decisions requires a new design review before implementation changes.
