# Python-native Skill Authoring v0.1 - Design Proposal

**Status:** Revised Draft design candidate. API freeze, ADR acceptance and implementation remain pending independent review.
**Repository:** odango-chan/ca-runtime-next
**Tracking:** Issue #13 / PR #16
**Design revision base:** `047248cdc025bc315c79dacb546b31baa5ca4089` (PR #16 head reviewed by integration review `6255814568`)
**Target base:** `main @ c006e773e8105eb608685bee65b8e94b13cc0992`
**Scope:** Independent Python-native Runtime. No dependency on the current YAML E2E, ca-agent-next, ca-skills #105, the Compiler `/2` contract or the frozen CA-SL 1.6.0 artifacts.

## 0. How to read this revision

This revision closes the four P1 findings and the five P2 findings of the integration review at `047248c`. It is a design-only document. It does not implement the Runtime, does not modify PR #15, does not claim a Fake Host acceptance pass, and does not change `main`.

The revision is organized so that an implementer who did not participate in the prior review can build the v0.1 Runtime from this document alone:

- Sections 1-3 fix the public authoring and binding surface.
- Section 4 fixes `Source -> Parse -> Validate -> Lower -> Register -> Execute` and the pre-import execution boundary (P1-01).
- Sections 5-6 fix Node discovery, transfer, binding capture, dataflow dominance and `.pyi` generation.
- Section 7 fixes the Schema registry and canonical resolution (P1-02).
- Section 8 fixes per-call identity, result, commit proof and Evidence binding (P1-03).
- Section 9 fixes the single shared execution kernel and the ownership split (P1-04).
- Sections 10-11 fix outcome, UNKNOWN, Goal, action budget and Predicate exception mapping.
- Section 12 fixes the closed AST grammar and separates structural bounds from execution bounds.
- Section 13 pins the MAS Create Fake Host fixture request, per-call arguments, outputs and states.
- Section 14 fixes the test design and acceptance conditions.
- Sections 15-18 fix implementation sequencing, non-goals, requirement traceability and open items.

Conventions in this document:

- `MUST`, `MUST NOT`, `SHOULD` and `MAY` are requirements on the implementation.
- "Run" means one bound Invocation execution. "Skill" means the source module plus its bound contract.
- A "fixture" means deterministic test material committed to this repository, never a real Owner, Provider, 5GC or YAML E2E artifact.
- The words "frozen" and "accepted" are not used for this design itself: this PR remains OPEN / Draft and the design is not frozen by its author.

## 1. Decision summary

v0.1 keeps Python as the authoring syntax but does not execute ordinary imported Python modules. A Skill is a small statically analyzable Python subset that is loaded from source, parsed, validated, lowered, registered and only then executed. The Runtime owns the validated/lowered artifact; Host owns Invocation validation, authorization, external dispatch, Owner proof and Reconcile.

The candidate surface is unchanged from the previous revision, with the closure decisions added:

- Top-level `@node` functions. The unique entry is inferred from the validated control-flow graph; `@node(entry=True)` is not part of v0.1.
- `ctx.input` is a read-only, Schema-typed view of the Host-validated request.
- `ctx.use(C.CAPABILITY, keyword=value, ...)` is the only Capability invocation API for READ and MUTATION. The result is captured from its simple assignment name by the AST pass; authors do not provide `bind=`.
- `ctx.precondition(P.PREDICATE, ...)` and `ctx.postcondition(P.PREDICATE, ...)` use canonical Predicate references from an immutable registry.
- Ordinary Python `if / elif / else` expresses branches.
- `ctx.next(node_name)` is an immediate, terminal control transfer for the current Node, lowered to a private return token.
- `ctx.succeed()`, `ctx.fail(reason)`, `ctx.unknown(reason)` and `ctx.stop()` terminate the Run.
- Cross-Node results use a read-only reference such as `create_context.context.session_keys`.
- `C.NAME` and `P.NAME` resolve to canonical bound objects, not to locally declared Schemas or Predicates.
- `run_nodes()` accepts a `RegisteredSkill` produced by the validated pipeline; it does not accept an imported Python module.
- Capability calls, mutation tracking, receipt/proof verification, Evidence verification, the Observation epoch, the action budget, UNKNOWN, Reconcile and terminal/Goal outcomes all remain in one shared execution kernel.

The v0.1 authoring API does not expose `@procedure`, `@check`, explicit `bind=`, a separate Graph DSL, `goto()`, author-written `return`, a handwritten Evidence map, module-level executable statements, or dynamic Node registration.

### 1.1 The lifecycle fixed by this revision

~~~text
SkillSource (bytes + sha256)
  -> parse_skill            -> ParsedSkillModule
  -> validate_skill         -> ValidatedSkillModule   (no Python module was imported or executed)
  -> lower_skill            -> LoweredSkillModule     (validated AST lowered and compiled)
  -> register_skill         -> RegisteredSkill        (Node table + contract + Schema snapshot)
  -> run_nodes              -> RunResult
~~~

The only step that executes any part of the Skill source is `lower_skill` compiling the already validated, decorator-free, statement-restricted AST image, and `run_nodes` calling the resulting Node functions. The module is never imported with `importlib`, never has its decorators applied by Python import machinery, and never has module-level executable statements.

### 1.2 Invariants that must not be weakened

1. No Capability dispatch occurs before the source has passed `validate_skill` and `register_skill`.
2. No `run_nodes()` call can be made with a raw Python `ModuleType`, a plain function, a path, or a partially validated artifact.
3. A `UseResult` always belongs to exactly one call id in its Run; Receipt, Commit Proof and verified Evidence always resolve back to that call id or to the explicitly documented prior mutation.
4. A mutation that might have been dispatched never silently disappears. It either has a verified commit proof or is recorded as `OUTCOME_UNKNOWN`.
5. A call that was not dispatched never receives a `MutationRecord`, a Receipt, a Commit Proof, or `CommitState.NOT_COMMITTED`.
6. After any blocker, no further Capability dispatch occurs in that Run; only terminal Nodes may execute.
7. A Goal PASS is valid only in the latest Observation epoch and only through the shared kernel goal gate.
8. The Node runner and the legacy `run_procedure` path use the same internal execution-state kernel; they may differ only in author API adapters.
9. AST validation and source/AST limits are authoring controls, not a security sandbox and not a CPU/memory execution bound.
10. Host remains authoritative for authorization, dispatch accounting including internal Reconcile reads, Owner proof, Receipt creation and Reconcile.

## 2. Relationship to Issue #13, PR #15 and existing ADRs

### 2.1 PR #15 disposition (P2-05)

PR #15 is an executable prototype on `feat/node-runtime-slice-20261209` with a materially different authoring contract:

| Concern | v0.1 design candidate (this document) | PR #15 prototype |
|---|---|---|
| Entry | Infer the unique zero-in-degree Node | `@node(entry=True)` |
| Result binding | AST captures a simple assignment name | Explicit `ctx.use(..., bind="name")` |
| Static analysis | Source AST + CFG + binding dataflow + `.pyi` | Executed trace only, no AST frontend |
| Transfer | AST-lowered private return token | `BaseException`-derived signal |
| Predicate | Canonical `PredicateRef` registry | Existing `@check` callable |
| Input surface | `run_nodes(RegisteredSkill, ...)` | `run_nodes(ModuleType, ...)` |
| Schema binding | `SchemaRegistry` / `SchemaResolver` | No Schema registry |

The disposition is fixed as follows:

- PR #15 is **not** the v0.1 normative authoring contract and **not** a merge target. Its implementation conventions MUST NOT be reused for v0.1: no `entry=True`, no author-supplied `bind=`, no `BaseException` transfer, no raw `ModuleType` entrypoint.
- PR #15 remains OPEN / Draft and unchanged during this design revision. Its prototype tests remain useful evidence about the existing `run_procedure`/Host semantics, but they are not v0.1 acceptance evidence.
- If ADR 0004 is accepted and a v0.1 implementation PR is opened, the owning maintainer MUST make one explicit follow-on decision for PR #15: close it as superseded historical prototype evidence, or keep it labeled non-mergeable historical evidence. It MUST NOT remain an equally mergeable implementation of the public authoring API. This design revision does not perform that disposition and does not close PR #15.
- A v0.1 implementation MUST NOT be blocked on PR #15 being merged, rebased or copied.

### 2.2 ADR relationship

- ADR 0001 remains the accepted baseline for the existing `run_procedure` prototype. The proposed ADR 0004 records the v0.1 amendment; it does not silently rewrite ADR 0001 on `main`.
- ADR 0003 remains attached to PR #15's prototype history and is not modified by this revision.
- ADR 0004 remains Proposed until an independent review accepts it. This document does not mark it accepted.
- The existing `run_procedure` prototype is not migrated, removed or given a compatibility adapter. Node mode has its own `NodeSkillContract`; both modes are required to delegate to the shared kernel described in Section 9.

### 2.3 Sequencing and authorization note

Issue #13 and ca-agent-next #197 record a sequencing gate: the YAML E2E must complete before Python-native implementation work resumes. This revision is a **design-only closure** performed under the maintainer's explicit instruction, while #197 is still OPEN. It does not start implementation, does not change `main`, and does not claim the gate is satisfied.

The following remain gated and are NOT authorized by this document:

- implementing the kernel extraction, source pipeline, Node Runtime, Predicate engine or `.pyi` generator;
- materializing or claiming a passing MAS Create Fake Host fixture;
- merging PR #16, marking it Ready, approving ADR 0004, releasing or tagging;
- changing PR #15, ca-skills #105, ca-agent-next, the YAML E2E, CA-SL 1.6.0, Compiler `/2` or Owner MAS 1.6.0.

### 2.4 Scope boundary

- Work in ca-runtime-next only.
- No edit to or dependency on ca-skills #105.
- No binding to the current YAML E2E, its acceptance scripts, or its release sequence.
- No MAS business logic in Runtime core.
- MAS Create is an external authoring and Fake Host acceptance fixture only.
- No change to existing Receipt, Evidence, CommitState, replay, authorization or Reconcile guarantees.
- This PR remains documentation/design only: no Runtime implementation or passing integration test is claimed.

## 3. Author-facing API

### 3.1 Minimal example

The example shows the public shape. `C` and `P` are namespaces of canonical binding aliases supplied by the Host-bound `NodeSkillContract`; they are not locally redefined Schemas or Predicates. The alias names in the example are fixture aliases fixed in Sections 7 and 14.1.

~~~python
from ca_runtime import CallStatus, Verdict, node
from contract import C, P


@node
def admit_request(ctx):
    verdict = ctx.precondition(P.MAS_CREATE_REQUEST_ADMITTED, request=ctx.input)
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
    if validation.call_status is not CallStatus.OK:
        ctx.next(failed)

    ctx.next(secondary_auth)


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

    verdict = ctx.postcondition(P.MAS_SM_CONTEXT_ESTABLISHED, context=context)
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

Notes that are normative, not stylistic:

- `decoded` is not a string alias supplied by the author; the validator captures the simple assignment target of one direct `ctx.use()` call.
- `decoded.call_status` is Runtime framework metadata. `decoded.status` is a business output field of the Decode Schema. The two are distinct namespaces.
- `ctx.input` is a read-only, structurally validated request view, not an arbitrary Python object.
- The complete MAS fixture is fixed in Section 13; the abbreviated example is not a replacement for its acceptance assertions.

### 3.2 Public signatures and types

The v0.1 author-facing signatures are fixed as follows:

| API | Signature | Meaning |
|---|---|---|
| Node | `@node def name(ctx): ...` | Declare one top-level Node. `@node` takes no arguments and is not applied at import time. |
| Input | `ctx.input: RequestView` | Read-only, Schema-validated Invocation request view. |
| Subject | `ctx.subject: Subject` | Opaque Host-issued subject reference; never interpreted by the Skill. |
| Capability | `ctx.use(capability: CapabilityBinding, /, **arguments: object) -> UseResult` | Invoke one canonical READ or MUTATION Capability. |
| Precondition | `ctx.precondition(predicate: PredicateBinding, /, **bindings: object) -> Verdict` | Evaluate a `PRECONDITION` Predicate. |
| Postcondition | `ctx.postcondition(predicate: PredicateBinding, /, **bindings: object) -> Verdict` | Evaluate a `POSTCONDITION` Predicate, including Evidence binding. |
| Transfer | `ctx.next(target: NodeHandle) -> NoReturn` | Transfer to one statically declared Node; the current Node returns immediately. |
| Success | `ctx.succeed() -> NoReturn` | Attempt Goal-gated successful termination. |
| Failure | `ctx.fail(reason: str) -> NoReturn` | Terminate as `RunStatus.FAILED`. |
| Unknown | `ctx.unknown(reason: str) -> NoReturn` | Terminate as `RunStatus.UNRESOLVED`. |
| Safe stop | `ctx.stop() -> NoReturn` | Terminate using the recorded blocker, or `STOP_WITHOUT_BLOCKER`. |

The framework enums retain their existing names and values:

- `CallStatus`: `OK`, `FAILED`, `DENIED`, `OUTCOME_UNKNOWN`.
- `CommitState`: `COMMITTED`, `NOT_COMMITTED`, `OUTCOME_UNKNOWN`.
- `Verdict`: `PASS`, `FAIL`, `UNKNOWN`.
- `RunStatus`: `SUCCEEDED`, `FAILED`, `SAFE_STOPPED`, `UNRESOLVED`.

There are no convenience properties such as `verdict.is_fail()` or `call_status.is_unknown()` in v0.1. Authors compare canonical enum members directly, for example `verdict is Verdict.FAIL` and `result.call_status is CallStatus.OUTCOME_UNKNOWN`.

`UseResult` exposes framework metadata and Schema-validated business output through one read-only view:

- `call_id: int` - stable, Run-scoped call identity (Section 8).
- `capability: Capability` - the exact canonical Capability object.
- `effect: CapabilityEffect` - `READ` or `MUTATION`.
- `call_status: CallStatus`.
- `dispatch_state: DispatchState` - `NOT_DISPATCHED`, `DISPATCHED` or `PRESUMED_DISPATCHED`.
- `commit_state: CommitState | None` - `None` for READ and for any call that was not dispatched; otherwise a verified state.
- `receipt: Receipt | None`.
- `commit_proof: CommitProof | None`.
- `mutation: MutationRecord | None`.
- `prior_mutation: MutationRecord | None`.
- `evidence: tuple[EvidenceRef, ...]`.
- `reason: str | None`.
- Business output fields, as declared by the exact output SchemaRef. They are readable only when the call is `OK` and only under the path refinement rules in Section 6.5.

`ctx.input` is a read-only `RequestView` that implements `Mapping[str, object]` and attribute access for declared top-level fields. Values passed as Capability arguments or Predicate bindings are deep-copied into plain JSON-compatible structures at the boundary; the read-only view exists only so Skill code cannot mutate a stored result. Predicate evaluators receive the same deep-copied, read-only validation view, never a live Host object.

The names `call_id`, `capability`, `effect`, `call_status`, `dispatch_state`, `commit_state`, `receipt`, `commit_proof`, `mutation`, `prior_mutation`, `evidence`, `reason` and `output` are reserved framework names and MUST NOT be declared as business output fields.

### 3.3 NodeSkillContract and bound metadata

`NodeSkillContract` is the Node-mode contract. It is constructed by the trusted Host binding step from canonical Owner/Provider metadata and test-fixture metadata. Runtime never imports `contract.py` and never executes it.

~~~python
@dataclass(frozen=True)
class NodeSkillContract:
    event_type: str
    request_schema: SchemaRef
    capabilities: tuple[CapabilityBinding, ...]
    predicate_registry: PredicateRegistry
    goal_predicates: tuple[PredicateRef, ...]
    max_actions: int | None
    schema_registry: SchemaRegistry
    contract_id: str
~~~

Binding rules:

- `event_type` is a non-empty string and must equal the Host-validated `Invocation.event_type`.
- `request_schema` is a `SchemaRef` resolved through `schema_registry`; the request value MUST validate against it before any Node executes.
- `capabilities` contains unique aliases, unique canonical `Capability` objects and unique `capability_id`/`callable_id` pairs. Each binding carries its input SchemaRef, output SchemaRef, effect, Evidence guarantees and Receipt requirement.
- `predicate_registry` is immutable for the lifetime of a Run and resolves every `PredicateRef` used by the Skill.
- `goal_predicates` is a non-empty tuple of unique `PredicateRef` values, each resolving to a `POSTCONDITION` contract.
- `max_actions` is `None` or a positive `int`. The effective budget is fixed in Section 10.4.
- `schema_registry` is an immutable snapshot. `contract_id` is a stable digest over the canonical contract content (see Section 7.5).
- The contract does not contain the source text, the source path, the imported Skill module, or any author-declared Schema replacement.

### 3.4 Predicate contract, registry and evaluation

~~~python
@dataclass(frozen=True, order=True)
class PredicateRef:
    predicate_id: str


class PredicatePhase(StrEnum):
    PRECONDITION = "PRECONDITION"
    POSTCONDITION = "POSTCONDITION"


@dataclass(frozen=True)
class PredicateEvidenceSlot:
    name: str
    capability: Capability
    guarantee: str
    value_schema: SchemaRef


@dataclass(frozen=True)
class PredicateContract:
    ref: PredicateRef
    phase: PredicatePhase
    bindings_schema: SchemaRef
    evidence_slots: tuple[PredicateEvidenceSlot, ...]
    evaluator: PredicateEvaluator


PredicateEvaluator = Callable[[Mapping[str, object]], Verdict]


class PredicateRegistry(Protocol):
    def resolve(self, ref: PredicateRef) -> PredicateContract: ...
    def snapshot_digest(self) -> str: ...
~~~

Rules:

- `PredicateRef` is a typed immutable identifier, not an executable function supplied by Skill source. Duplicate or unknown references fail binding.
- A `PRECONDITION` contract has no Evidence slots. A `POSTCONDITION` contract declares every required Evidence slot exactly once.
- `ctx.precondition()` accepts only a `PRECONDITION` contract. `ctx.postcondition()` accepts only a `POSTCONDITION` contract. A phase mismatch is a binding error before evaluation.
- The supplied keyword names MUST exactly match the properties of `bindings_schema`; missing, extra, duplicated or wrongly typed bindings fail closed before the evaluator runs.
- For each Evidence slot, the keyword argument with the slot name MUST be a `UseResult` whose `capability is slot.capability`, whose `call_status is CallStatus.OK`, and whose Evidence contains the exact `slot.guarantee`. The evaluator receives the validated output value under that name.
- The evaluator is trusted pure code supplied by the bound contract package, not by Skill source. It may not dispatch Capabilities, perform I/O, mutate Runtime state, or call Reconcile.
- The evaluator MUST return exactly one `Verdict`. Exception mapping is fixed in Section 11.1: an evaluator exception becomes `Verdict.UNKNOWN` with reason `CHECK_EXCEPTION`, never `PASS` and never a known business `FAIL`.

### 3.5 C and P alias binding (P1-02)

`C.NAME` and `P.NAME` are not runtime lookups. The validator resolves each source attribute to an exact bound object:

- `C.NAME` resolves to one `CapabilityBinding` in `NodeSkillContract.capabilities`. Its `.capability` is the exact canonical `Capability` object; identity is checked against `contract.capabilities` and `installed_capabilities` at run binding. A string ID, a computed attribute, an alias declared only in source, or a second object with the same IDs is rejected.
- `P.NAME` resolves to one `PredicateBinding` whose `.contract.ref` is in `predicate_registry`. A name absent from the bound predicate namespace, a stale registry snapshot, or a duplicate alias is rejected.
- Alias rules: `^[A-Z][A-Z0-9_]*$`, unique within its namespace, not shadowed by a local assignment, and declared by the Host-bound contract. There is no fallback to a global name, module registry or dynamic `getattr`.
- During lowering, `C.NAME` is replaced by a private constant reference to the canonical binding object, and `P.NAME` is replaced by a private constant reference to the canonical `PredicateRef`. Runtime never performs a namespace attribute lookup for C/P.
- A source-level `from contract import C, P` line is a declaration used by the validator and by `.pyi` tooling. It is stripped before compilation; the compiled image receives bound constants from the Host. The `contract` module is not imported or executed by Runtime.

## 4. Source pipeline and module execution boundary (P1-01)

### 4.1 Source acquisition and identity

A Skill source is supplied as data, never as an already imported module.

~~~python
@dataclass(frozen=True)
class SkillSource:
    skill_id: str
    module_name: str          # v0.1: exactly "procedure"
    source_text: str
    source_sha256: str        # lowercase hex SHA-256 of the exact UTF-8 bytes
    byte_length: int
    origin: SourceOrigin      # INSTALLED_PACKAGE or TEST_FIXTURE

    @classmethod
    def from_bytes(cls, skill_id: str, data: bytes, *, origin: SourceOrigin) -> SkillSource: ...
    @classmethod
    def from_text(cls, skill_id: str, text: str, *, origin: SourceOrigin) -> SkillSource: ...


def load_skill_source(
    skill_id: str,
    *,
    path: str,
    max_bytes: int = 131_072,
) -> SkillSource: ...
~~~

Rules:

- `load_skill_source` reads exactly one explicitly named file. It does not scan directories, resolve packages, execute imports, follow a package `__init__`, or discover Skills. The path is selected by the Host/loader, not by the Runtime.
- The file is decoded as UTF-8 (a UTF-8 BOM is rejected). Source size is checked before parsing. The byte length and SHA-256 digest are part of the source identity.
- `SkillSource.from_bytes`/`from_text` recompute the digest; a constructed `SkillSource` whose digest does not match its bytes is invalid.
- `skill_id` is the Host-selected Skill identity from trusted package metadata, not derived from the file path or directory name.
- The source text is the only author-controlled input to `parse_skill`. File-system and network access are not part of the pipeline.
- `source_sha256` plus `contract_id` plus `schema_registry.digest` plus the grammar version form the Skill module identity recorded in `ValidatedSkillModule` and `RegisteredSkill`.

### 4.2 Pipeline stages and signatures

~~~python
def parse_skill(
    source: SkillSource,
    *,
    limits: ParseLimits = DEFAULT_PARSE_LIMITS,
) -> ParsedSkillModule: ...


def validate_skill(
    parsed: ParsedSkillModule,
    *,
    contract: NodeSkillContract,
) -> ValidatedSkillModule: ...


def lower_skill(
    validated: ValidatedSkillModule,
) -> LoweredSkillModule: ...


def register_skill(
    lowered: LoweredSkillModule,
    *,
    contract: NodeSkillContract,
) -> RegisteredSkill: ...


def prepare_skill(
    source: SkillSource,
    *,
    contract: NodeSkillContract,
) -> RegisteredSkill:
    """Parse, validate, lower and register in that order. The only convenience entry."""
    return register_skill(
        lower_skill(validate_skill(parse_skill(source), contract=contract)),
        contract=contract,
    )
~~~

Stage responsibilities:

| Stage | Input | Output | May execute Skill code? | Key checks |
|---|---|---|---|---|
| Load | bytes/path | `SkillSource` | No | Size, UTF-8, digest, single file |
| Parse | `SkillSource` | `ParsedSkillModule` | No | `ast.parse`, structural limits, syntax location |
| Validate | `ParsedSkillModule` + contract | `ValidatedSkillModule` | No | Closed grammar, Node graph, capture/dataflow, alias resolution, Schema refs, request/Predicate bindings, `.pyi` inputs |
| Lower | `ValidatedSkillModule` | `LoweredSkillModule` | No | AST rewrite, decorator stripping, constant injection, compile, code digest |
| Register | `LoweredSkillModule` + contract | `RegisteredSkill` | No | Contract/source/module identity, entry, Node table, Runner binding, no raw module exposure |
| Execute | `RegisteredSkill` + Host + Invocation | `RunResult` | Yes, through lowered Node functions only | Request/budget/identity binding checks, kernel dispatch, terminal mapping |

The text `execute` in a diagnostic or report means "call the lowered Node functions through the Node runner", never "import and run procedure.py".

### 4.3 Parsed and Validated artifacts

~~~python
@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str
    line: int
    column: int
    end_line: int | None = None
    end_column: int | None = None


@dataclass(frozen=True)
class ParsedSkillModule:
    _construction_token: object
    source: SkillSource
    tree: ast.Module
    diagnostics: tuple[Diagnostic, ...]   # empty when parse succeeded


@dataclass(frozen=True)
class SourceSpan:
    line: int
    column: int
    end_line: int
    end_column: int


@dataclass(frozen=True)
class CaptureDef:
    node_name: str
    local_name: str
    capability: Capability
    output_schema: SchemaRef
    site: SourceSpan


@dataclass(frozen=True)
class ValidatedNode:
    name: str
    parameters: tuple[str, ...]           # exactly ("ctx",)
    body: tuple[ast.stmt, ...]            # validated body, decorator already detached
    captures: tuple[CaptureDef, ...]
    transfer_targets: tuple[str, ...]
    terminal_calls: tuple[str, ...]
    site: SourceSpan


@dataclass(frozen=True)
class ControlFlowGraph:
    entry: str
    nodes: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]
    terminal_nodes: tuple[str, ...]


@dataclass(frozen=True)
class BindingFact:
    reader_node: str
    producer_node: str
    assignment_name: str
    site: SourceSpan
    output_schema: SchemaRef
    definition: CaptureDef


@dataclass(frozen=True)
class ValidatedSkillModule:
    _construction_token: object
    source: SkillSource
    module_id: str                        # digest over source + contract + schema + grammar
    nodes: tuple[ValidatedNode, ...]
    entry: str
    graph: ControlFlowGraph
    captures: tuple[CaptureDef, ...]
    binding_facts: tuple[BindingFact, ...]
    diagnostics: tuple[Diagnostic, ...]   # empty for a valid module
~~~

`ValidatedSkillModule` and `LoweredSkillModule` are construction-guarded:

- Each type has a private module-level sentinel field. Its `__post_init__` rejects construction without that exact sentinel object.
- Only `validate_skill`, `lower_skill` and `register_skill` construct them.
- A caller cannot build a `ValidatedSkillModule` from a `ModuleType`, a function, a dict, a pickle or a hand-written AST and pass it to `lower_skill`.
- The guard is a correctness boundary, not a Python security boundary. The design does not claim that hostile in-process Python cannot subvert it; v0.1 executes only trusted source (Section 12.4).

### 4.4 Registration artifact

~~~python
@dataclass(frozen=True)
class NodeHandle:
    name: str
    index: int


@dataclass(frozen=True)
class RegisteredSkill:
    _construction_token: object
    skill_id: str
    module_id: str
    source_sha256: str
    contract: NodeSkillContract
    schema_registry_digest: str
    predicate_registry_digest: str
    entry: NodeHandle
    nodes: tuple[tuple[NodeHandle, Callable[[NodeExecutionContext], object]], ...]
    exec_namespace_digest: str
~~~

`RegisteredSkill` is the only accepted input to `run_nodes`. It is immutable and contains:

- the source identity and module identity;
- the exact `NodeSkillContract` and its immutable Schema/registry snapshots;
- the inferred entry Node handle;
- the lowered, validated Node callables in a fixed order;
- the digest of the injected execution namespace.

`callable` objects are never exposed to Skill source. Skill source receives only `ctx`; cross-Node access goes through `ctx._read_output` lowered calls.

### 4.5 Decorator collection: AST, not Python import

`@node` is collected by the validator, not by Python's decorator machinery:

1. The parser reads the module.
2. The validator recognizes a top-level `FunctionDef` whose decorator list is exactly one `Name` reference matching the declared `node` import. `@node(...)`, stacked decorators, aliased decorators, qualified decorators and decorators on nested functions or classes are rejected.
3. The validator removes the decorator from the function definition in the validated body and records the Node declaration in source order.
4. Lowering emits a plain function definition with no decorator. The compiled namespace contains no `node` symbol that could have side effects; `node` is a static declaration only.
5. Duplicate Node names, duplicate decorator declarations, a decorated non-function, and a function decorated with more than one declaration are binding errors with source location.

Consequences:

- No `@node` body or module-level code runs before validation.
- No Python import of `procedure.py` occurs, so `@node` is never applied by `importlib`, and a failing decorator cannot have partially executed a module.
- The same AST is the single source of truth for Node discovery, the control-flow graph, capture dataflow and `.pyi` generation.

### 4.6 Lowering and execution image

`lower_skill` performs only these deterministic rewrites on the validated AST:

| Source form | Lowered form (private, not author API) |
|---|---|
| `name = ctx.use(C.NAME, k=v, ...)` | `name = ctx._use(<capture_id>, k=v, ...)` |
| `ctx.precondition(P.NAME, ...)` | `ctx._precondition(<predicate_ref>, ...)` |
| `ctx.postcondition(P.NAME, ...)` | `ctx._postcondition(<predicate_ref>, ...)` |
| `ctx.next(node)` | `return _NodeTransfer(<target_index>)` |
| `ctx.succeed()` | `return _NodeTerminal(<terminal token>)` |
| `ctx.fail(reason)` / `ctx.unknown(reason)` / `ctx.stop()` | `return _NodeTerminal(...)` |
| `C.NAME` | private constant bound to the canonical `CapabilityBinding` |
| `P.NAME` | private constant bound to the canonical `PredicateRef` |
| `other_node.assignment.field` | `ctx._read_output(<capture_id>, ("field",))` |
| `ctx.input.field` | `ctx._read_input(("field",))` |
| `@node` decorator | removed; registration comes from the validated Node table |
| allowed import statements | removed; names injected as constants |

The compiled execution namespace contains only:

- the lowered Node functions (plain functions, no decorators);
- immutable bound constants for `C`/`P` references, enum members used by the source, and Node target handles;
- `__name__` set to `SkillSource.module_name`;
- a minimal `__builtins__` mapping that does not expose `open`, `eval`, `exec`, `compile`, `__import__`, `getattr`, `setattr`, `vars`, `globals`, `locals`, `breakpoint`, `input` or subprocess/network helpers.

The minimal builtins map is a defense-in-depth measure for trusted code, not a sandbox claim. Node functions receive `ctx` as their only parameter and no HostPort reference.

### 4.7 `run_nodes` entry contract

~~~python
def run_nodes(
    registered: RegisteredSkill,
    *,
    host: HostPort,
    invocation: Invocation,
    installed_capabilities: tuple[Capability, ...],
) -> RunResult: ...
~~~

Before the first Node executes, `run_nodes` MUST perform these binding checks and fail with `BINDING_ERROR` before any dispatch:

1. `registered` is a genuine `RegisteredSkill` produced by `register_skill` (token and module identity).
2. `registered.contract.event_type == invocation.event_type`.
3. `invocation.request` is a JSON-object-compatible mapping validated against `registered.contract.request_schema`; invalid request is a binding error, not a Run failure.
4. `invocation.action_budget` is a positive `int`; `contract.max_actions` is `None` or a positive `int`; the effective budget is computed as in Section 10.4.
5. Every `CapabilityBinding.capability` in the contract is present by object identity in `installed_capabilities`.
6. Capability aliases, `capability_id` values and `callable_id` values are unique.
7. Every `goal_predicates` ref resolves to a `POSTCONDITION` contract and is unique.
8. The contract `schema_registry.digest()` and `predicate_registry.snapshot_digest()` equal `registered.schema_registry_digest` and `registered.predicate_registry_digest`, and all three equal the values folded into `registered.module_id`.
9. The Node table contains exactly the validated Nodes, the entry exists, and every transfer target is present.

`run_nodes` MUST reject a raw `ModuleType`, a `FunctionType`, a path string, a `ValidatedSkillModule`, a `LoweredSkillModule`, or any object that does not carry the `RegisteredSkill` token. There is no compatibility overload that accepts a module. The PR #15 `run_nodes(ModuleType, ...)` signature is not supported in v0.1.

### 4.8 Forbidden module-level effects

The grammar rejects every module-level statement except:

- an optional module docstring (no expression side effects);
- the exact allowlisted import forms in Section 12.1;
- top-level `@node` function definitions.

Consequently, the following are rejected before execution, not merely discouraged:

- module-level assignments, constants, factories, registries or decorators outside `@node`;
- `if __name__ == "__main__"`, top-level loops, prints, logging, file/network/process access;
- class definitions, nested function declarations, lambdas, comprehensions, `global`/`nonlocal`;
- dynamic registration, `sys.modules` mutation, import side effects, `importlib`, `exec`, `eval`, `compile`, `__import__`;
- calls to arbitrary functions at module level or inside Nodes;
- module-level `try`/`finally`/`with` and any construct that could execute cleanup around import or transfer.

Imports are declarations only: the validator checks the exact module and names, then lowering removes the import and injects canonical bound constants. Python's import machinery is not invoked for `procedure.py` or `contract.py`.

### 4.9 Pipeline diagnostics

All static failures are reported as located `Diagnostic` records and raise one `SkillValidationError` carrying them. The run never starts. Representative codes:

| Code | Stage | Meaning |
|---|---|---|
| `SOURCE_TOO_LARGE` | Load/Parse | Byte or line limit exceeded |
| `SOURCE_ENCODING_INVALID` | Load | Not UTF-8 or has a BOM |
| `PARSE_ERROR` | Parse | Python syntax error |
| `AST_NODE_LIMIT` / `AST_DEPTH_LIMIT` | Parse | Structural complexity bound exceeded |
| `IMPORT_NOT_ALLOWED` | Validate | Non-allowlisted import, alias or wildcard |
| `DECORATOR_INVALID` | Validate | Missing/extra/argument-bearing decorator or stacked decorator |
| `NODE_DUPLICATE` / `NODE_SIGNATURE_INVALID` | Validate | Duplicate Node name or parameters other than exact `ctx` |
| `ENTRY_NOT_UNIQUE` / `NODE_UNREACHABLE` / `GRAPH_CYCLE` | Validate | Invalid Node graph |
| `NODE_FALLTHROUGH` | Validate | A path can leave a Node without transfer or terminal call |
| `TRANSFER_TARGET_INVALID` | Validate | Target is not a direct Node in the same source |
| `CAPABILITY_ALIAS_UNKNOWN` / `CAPABILITY_IDENTITY_MISMATCH` | Validate | `C.NAME` not bound or not canonical |
| `PREDICATE_ALIAS_UNKNOWN` / `PREDICATE_PHASE_MISMATCH` | Validate | `P.NAME` not bound or wrong phase |
| `SCHEMA_REF_UNKNOWN` / `SCHEMA_FIELD_UNKNOWN` / `SCHEMA_TYPE_MISMATCH` | Validate | Schema resolution or field/type failure |
| `BINDING_NOT_DOMINATING` / `BINDING_AMBIGUOUS` / `BINDING_STATUS_UNAVAILABLE` | Validate | Capture/dataflow failure |
| `CAPABILITY_ARGUMENT_INVALID` | Validate / pre-dispatch | Argument mismatch against input Schema |
| `EVALUATOR_UNTRUSTED_IMPORT` | Validate | Predicate evaluator not from bound registry |
| `EXEC_IMAGE_INVALID` | Lower | Compiled image digest/symbol mismatch |
| `REGISTERED_SKILL_REQUIRED` / `RAW_MODULE_REJECTED` | Execute | Entry contract violation |
| `CONTRACT_MISMATCH` / `BUDGET_INVALID` / `CAPABILITY_NOT_INSTALLED` | Execute binding | Pre-run binding failure |

Static diagnostics are fail-closed. The Runtime never downgrades a static error to a runtime branch.

## 5. Node discovery, control flow and transfer

### 5.1 Declarations and entry inference

- Every Node is a top-level function decorated exactly once with `@node` (no arguments).
- Each Node has exactly one positional parameter named `ctx`. Defaults, variadic arguments, keyword-only parameters, positional-only markers and additional parameters are rejected.
- Node names are unique within the source and must be valid Python identifiers.
- All `ctx.next()` targets MUST be direct references to Nodes declared in the same source.
- The entry Node is the unique Node with zero incoming control-flow edges in the validated graph.
- Zero or multiple entry Nodes are static errors. There is no `entry=True` override in v0.1.
- Every Node must be reachable from the entry.
- The graph is acyclic. Loops, recursion and cycles are rejected; there is no implicit retry loop.
- Every path through a Node must terminate in `ctx.next()`, `ctx.succeed()`, `ctx.fail()`, `ctx.unknown()` or `ctx.stop()`. Falling off the end is a static error and a runtime fail-closed condition if it ever occurs.
- A Node with no incoming control edge other than the entry is unreachable and rejected.

The graph is derived from every branch of each validated `if / elif / else` and from statically resolved `ctx.next()` calls. Textual function order does not create edges.

### 5.2 Static graph construction

The validator builds a Node-level graph:

1. One vertex per declared Node.
2. For each Node, build the statement-level CFG of its body (Section 6.3).
3. Every `ctx.next(target)` terminator creates the edge `current -> target`.
4. Terminal calls create no outgoing edge and mark the Node terminal in the graph summary.
5. A non-terminating path is `NODE_FALLTHROUGH`.
6. Entry in-degree and reachability are computed on these edges.
7. A simple cycle check rejects any cycle reachable from the entry.
8. A self-transfer `ctx.next(current_node)` is a cycle and is rejected.

### 5.3 Transfer lowering: private return token, not an exception

`ctx.next()` and terminal calls are language intrinsics, not ordinary callback methods. They are recognized only as standalone expression statements and are lowered into a return from the current Node:

~~~python
@node
def decode_n1(ctx):
    decoded = ctx.use(C.PROTOCOL_NAS_5GSM_DECODE)
    if decoded.call_status is CallStatus.OUTCOME_UNKNOWN:
        ctx.next(unresolved)
    ctx.next(validate_subscription)
~~~

lowers to the semantic equivalent of:

~~~python
def decode_n1(ctx):
    decoded = ctx._use(0)
    if decoded.call_status is CallStatus.OUTCOME_UNKNOWN:
        return _NodeTransfer(3)      # target index for `unresolved`
    return _NodeTransfer(2)          # target index for `validate_subscription`
~~~

The implementation MUST NOT use a `BaseException`-derived transfer signal for v0.1. The accepted grammar rejects every construct that can run cleanup or intercept a return:

- `try`, `except`, `except*`, `finally`;
- `with` and `async with`;
- async functions, `await`, generators, `yield`, `yield from`;
- arbitrary helper calls and nested functions that could hide transfer interception;
- author-written `return`, `raise`, `assert`, `break`, `continue`, `pass`;
- any lambda, comprehension or class body.

This is the enforceable guarantee: for every accepted source program, a transfer is a function return, and the accepted grammar contains no construct that can intercept or override it. AST validation is still not a security sandbox (Section 12.4).

### 5.4 Node runner loop

~~~python
def _run_registered(registered, kernel, host, invocation) -> RunResult:
    ctx = NodeExecutionContext(kernel, registered)
    current = registered.entry
    while True:
        try:
            token = ctx._invoke_node(current)
        except Exception:
            kernel.block(RunStatus.FAILED, "NODE_EXCEPTION", node=current.name)
            return kernel.finish()
        match token:
            case _NodeTransfer(target):
                current = target
            case _NodeTerminal(terminal):
                return kernel.finish(terminal)
            case None:
                kernel.block(RunStatus.FAILED, "NODE_RETURNED_WITHOUT_TRANSFER", node=current.name)
                return kernel.finish()
~~~

Rules:

- `ctx._invoke_node` records a Node record before calling the lowered function. A Node call is never recursive; the graph is acyclic and the runner advances only on a transfer token.
- The target Node starts only after the current lowered function has returned. No statement after `ctx.next()` or a terminal call can run, because the lowered function has already returned.
- A malformed token, a target not in the Node table, a transfer after a terminal token, or a Node that returns a non-token value is a Runtime protocol failure and terminates the Run as `FAILED` with a precise reason. Static validation prevents these in accepted source; the runtime check is a fail-closed backstop.
- The active Node name is recorded on every call and check so each `UseResult` and `CallRecord` is traceable to the Node that issued it.

### 5.5 Immediate-exit and control-transfer tests

The guarantee is tested at three levels:

1. A lowered Node body with a sentinel statement after `ctx.next()` never executes the sentinel.
2. A lowered `if / elif / else` chain proves that only the selected branch's transfer is returned.
3. Source-level negative tests prove that `try/finally`, `except BaseException`, a suppressing `with` manager, a helper call and an author-written `return` cannot be represented in validated source at all.

A sentinel test alone is insufficient; the negative grammar tests are mandatory acceptance criteria (Section 14.4).

### 5.6 Terminal behavior

- `ctx.succeed()` returns a terminal success token only if no blocker exists, every Goal Predicate has a current PASS, and all existing success gates pass. Otherwise the kernel returns the existing failure or unresolved outcome.
- `ctx.fail(reason)` requires a non-empty `str`, records a `FAILED` blocker and returns a terminal token. Prior committed effects and their Receipts remain recorded.
- `ctx.unknown(reason)` requires a non-empty `str`, records an `UNRESOLVED` blocker and returns a terminal token. It is an outcome marker only; it does not call Reconcile, retry an operation, or dispatch a new mutation.
- `ctx.stop()` returns a terminal token using the recorded blocker. With no blocker it records `STOP_WITHOUT_BLOCKER` and terminates as `FAILED`.
- A terminal call is a standalone statement only. It cannot be assigned, stored, returned, passed as an argument, or used inside an expression.
- An unresolved or failed path may route to a dedicated terminal Node for a stable reason code. After a blocker, that Node may not issue another Capability call; the kernel enforces this dynamically and the static authoring pattern routes directly to terminal Nodes.

## 6. Binding capture, cross-Node references and dataflow

### 6.1 Assignment capture grammar

The only accepted Capability-result binding form is one simple assignment whose right-hand side is one direct `ctx.use()` call:

~~~python
context = ctx.use(C.MAS_SC_CREATE_SM_CONTEXT, ...)
~~~

The AST lowerer rewrites it to an internal single-evaluation capture equivalent to:

~~~python
context = ctx._use(17, ...)      # 17 is the capture id assigned by the validator
~~~

Rules:

- The assignment target MUST be one simple local name. Reassignment, augmented assignment, destructuring, tuple/list unpacking, chained assignment, aliasing, deletion, walrus, `global`/`nonlocal` and shadowing are rejected.
- The right-hand side MUST be one direct `ctx.use()` call. `ctx.precondition()`/`ctx.postcondition()` results have their own assignment rule (one simple name, one direct call) and are not Capability captures.
- One assignment per local name per Node. A second assignment to the same name is `BINDING_AMBIGUOUS`, even if it is the same Capability.
- Capture records the returned `UseResult` in the current Run under `(node_name, assignment_name)`. It does not capture `locals()`, inspect stack frames, persist outputs between Runs, or expose mutable objects.
- A failed or unresolved call may still have a `UseResult` binding so the author can inspect `call_status` and `commit_state`; the binding is never populated with fabricated or stale business data.
- Capture ids are deterministic source-order integers recorded in `ValidatedSkillModule`. Lowered code uses ids, not names, so a runtime namespace lookup cannot be spoofed by a local variable with the same name.

### 6.2 Cross-Node output namespace

Each decorated Node symbol resolves, during an active Run, to a read-only output namespace backed by that Run's binding store. Therefore:

~~~python
create_context.context.session_keys
~~~

means "the `UseResult` named `context` captured while Node `create_context` executed, followed by the declared output field `session_keys`".

The reference is validated statically and lowered to:

~~~python
ctx._read_output(<capture_id_of_create_context_context>, ("session_keys",))
~~~

Rules:

- The namespace is not a mutable module global. Access outside the active Run, before the producer assignment has executed, after the Run has closed, or to an unavailable binding raises a binding error.
- A reference is accepted only when the exact producer assignment dominates the read (Section 6.4). Node-level dominance alone is insufficient.
- Business fields are readable only on paths where `call_status is CallStatus.OK` is proven (Section 6.5).
- Values are defensive read-only views or deep-copied immutable snapshots. Mutating a prior Node's output is forbidden; lists and mappings are exposed read-only, and assignment to a field is not part of the grammar.
- The binding store is per Run and is discarded when the Run closes. No result survives a Run; no global cache is consulted.
- A Node may read its own earlier capture by its local name; a later Node reads the producer Node's namespace. The short local name is not visible in another Node.

### 6.3 Statement-level and inter-Node CFG

The validator builds an explicit CFG per Node body:

- Entry and exit blocks.
- One block per straight-line statement sequence.
- `if` conditions create two outgoing edges; `elif` is a nested `if`; `else` is the alternative edge.
- Each `ctx.next()`/terminal call is a terminator with no normal successor.
- Any reachable block that falls off the Node is `NODE_FALLTHROUGH`.
- The graph is small because the grammar has no loops, `try`, `with`, `match`, async or arbitrary calls.

It then composes the inter-Node CFG by substituting each transfer edge with the successor Node's entry block. A Node can be entered multiple times only through different predecessors; the graph remains acyclic. Composition is symbolic, not a runtime trace.

The combined graph is the basis for:

- unique-entry inference;
- reachability and acyclicity;
- binding-level dominance;
- status-refinement dataflow;
- `.pyi` capture discovery.

### 6.4 Binding-level dominance algorithm

The analyzer MUST prove dominance for the exact assignment site that creates each binding:

1. Identify the exact `name = ctx.use(...)` assignment statement and its capture id.
2. Build the statement-level CFG for the producer Node.
3. Build the combined inter-Node CFG for the Skill.
4. Compute the dominator set of every statement block using the standard iterative dominator algorithm on the combined graph.
5. For each read of `producer_node.assignment_name.field` or of the local name in the same Node, require that the assignment block dominates the read block.
6. At a branch join, require all incoming paths to carry the same unique binding definition. A binding created on only one side of a branch is unavailable after the join; there is no implicit `None`.
7. Reject multiple definitions, reassignment, aliasing and branch-dependent definitions of the same binding.
8. Reject a read in a Node that is reachable without first executing the exact assignment. Node reachability is not enough.
9. Reject a read that is only reachable through a cycle (no cycles exist) or through an unreachable path (the path is rejected earlier).

The following is rejected even though Node `create` dominates Node `consume`:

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
    ctx.use(C.READ_TOKEN, token=create.token.value)
~~~

`create.token` is assigned on only one branch; it is not available after the join and therefore not available at `consume`.

Diagnostics distinguish:

- `BINDING_NOT_DOMINATING`: no path or not every path executes the assignment;
- `BINDING_AMBIGUOUS`: more than one definition or a join with conflicting definitions;
- `BINDING_STATUS_UNAVAILABLE`: the read is dominated but the OK refinement is not proven.

### 6.5 Status-sensitive output availability

A `UseResult` binding is available for reading framework metadata immediately after the call returns. Business output fields are available only where the analyzer proves `call_status is CallStatus.OK`.

The v0.1 analyzer recognizes only these guard forms in branch conditions:

- `result.call_status is CallStatus.OK`
- `result.call_status is not CallStatus.OK`
- `result.call_status == CallStatus.OK`
- `result.call_status != CallStatus.OK`

where `result` is a captured `UseResult` in the same Node. The `if` true edge carries the `OK` fact for `is`/`==`; the false edge carries `not OK`. `elif`/`else` refine the same way. Negating with `not` is allowed only around one of these exact comparisons.

A path that does not prove `OK` cannot read business output fields. If the analyzer cannot prove the refinement, it rejects the reference with `BINDING_STATUS_UNAVAILABLE`; it does not silently expose `None` or an empty object. Runtime performs the same check at dereference time as a fail-closed backstop: reading a business field from a non-OK result raises `OUTPUT_UNAVAILABLE` and terminates the Run as `FAILED`.

For mutation results, `commit_state`, `receipt` and `commit_proof` are framework metadata and may be inspected independently of business output availability. A `COMMITTED` state is not by itself proof that an unrelated Goal Predicate passed.

### 6.6 Schema-aware field validation

For every accepted output reference, the validator:

1. Resolves the producer `CapabilityBinding.output_schema` through the `SchemaResolver`.
2. Walks the declared field path. At each step, checks that the field exists, that the containing object is statically typed (`additionalProperties: false` or an explicit property), and that the path is not inside an open/generic object.
3. Rejects unknown properties, access through an untyped object, array indexing other than literal integer indexes on fixed-shape arrays, slices, and dynamic attribute access.
4. For an open/generic nested object such as the Provider MAS Context `context: object`, allows a nested field only when a canonical Predicate bindings Schema or a fixture-only refinement Schema declares that field. Otherwise the reference is rejected and must go through a bound Predicate.
5. Checks that a write target is never a prior Node's output; assignment to a Node namespace is not in the grammar.

Static field typing is a compile-time diagnostic. The Host still validates the result value against the exact output Schema before the Runtime exposes it (Section 8.10); static and runtime checks are both required.

### 6.7 `.pyi` generation mechanism

The validator has enough information to generate stubs without importing or executing the Skill. Two deterministic artifacts are generated:

1. `contract.pyi` from `NodeSkillContract`, `SkillBindings` and `SchemaResolver`:

~~~python
class _C:
    PROTOCOL_NAS_5GSM_DECODE: CapabilityBinding[Nas5gsmDecodeOutput]
    MAS_SC_VALIDATE_SUBSCRIPTION: CapabilityBinding[MasScValidateSubscriptionOutput]
    ...

class _P:
    MAS_CREATE_REQUEST_ADMITTED: PredicateRef
    ...

C: _C
P: _P
~~~

2. `procedure.pyi` from `ValidatedSkillModule` and the resolver:

~~~python
class _CreateContextNode:
    def __call__(self, ctx: NodeContext) -> NoReturn: ...
    context: UseResult[MasScCreateSmContextOutput]

create_context: _CreateContextNode

def admit_request(ctx: NodeContext) -> NoReturn: ...
~~~

Generation rules:

- Output is deterministic: stable ordering by source order for Nodes, lexical order for aliases, exact schema digests in a header comment.
- Types are derived from the resolved JSON Schemas: `string -> str`, `integer -> int`, `number -> float`, `boolean -> bool`, `array -> tuple[...]` or `list[...]` per declared item type, `object` with closed properties -> `TypedDict`, enum/const -> `Literal`, required/optional -> `NotRequired`.
- `UseResult[T]` exposes framework metadata plus the typed business fields of `T`. It does not create a second Schema definition; it is a view over the canonical SchemaRef.
- `.pyi` generation is a tooling step, never a runtime import. Drift is detected by regenerating and comparing bytes in CI. A mismatch fails the check; it does not affect Run behavior.
- Generated stubs MUST NOT include invented fields, duplicate Schema content for canonical objects, or definitions that contradict `SchemaRegistry`.
- `generate_contract_stub(contract, resolver) -> str` and `generate_skill_stub(validated, *, contract, resolver) -> str` are the fixed tooling entry points. They do not require an imported module.

## 7. Schema registry and canonical resolution (P1-02)

### 7.1 SchemaRef and SchemaDefinition

~~~python
@dataclass(frozen=True, order=True)
class SchemaRef:
    schema_id: str      # exact canonical $id, including its version segment
    version: str        # exact pinned version, never "latest"


class SchemaOrigin(StrEnum):
    OWNER = "OWNER"
    PROVIDER = "PROVIDER"
    FIXTURE = "FIXTURE"


@dataclass(frozen=True)
class SchemaDefinition:
    ref: SchemaRef
    origin: SchemaOrigin
    canonical_uri: str          # the published $id
    digest: str                 # lowercase sha256 of RFC 8785-canonical JSON bytes
    document: Mapping[str, object]   # immutable/config-frozen JSON Schema mapping
~~~

Rules:

- Identity is `(schema_id, version)` and nothing else. A display name, file path or Python class is not an identity.
- `canonical_uri` MUST equal the published `$id` and MUST contain the same version. `resolve_named` is a bounded convenience lookup over the same registry; it is not an alternate identity.
- Resolution is exact. `latest`, version ranges, fallback to `main`, and "first matching name" are forbidden.
- The `document` is immutable (a frozen mapping view or a deep-frozen structure). A Skill cannot mutate a Schema, replace a definition at runtime, or register a new Schema during a Run.
- `digest` is computed over canonical JSON bytes, not Python `repr` or YAML whitespace.
- A duplicate `(schema_id, version)` with a different digest is `SCHEMA_CONFLICT` at binding time; the same digest is accepted idempotently.
- Every definition carries its origin. `FIXTURE` definitions are test material and cannot masquerade as published Owner/Provider Schemas.

### 7.2 SchemaRegistry

~~~python
class SchemaRegistry:
    @classmethod
    def from_definitions(cls, definitions: Iterable[SchemaDefinition]) -> SchemaRegistry: ...

    def resolve(self, ref: SchemaRef) -> SchemaDefinition: ...

    def resolve_named(self, canonical_uri: str) -> SchemaDefinition: ...

    def entries(self) -> tuple[SchemaDefinition, ...]: ...

    def digest(self) -> str: ...
~~~

- The registry is immutable after construction. There is no `register()` method on a live registry.
- `digest()` is the SHA-256 of the sorted canonical `(ref, origin, digest)` entries. It is part of `NodeSkillContract.contract_id` and `ValidatedSkillModule.module_id`.
- Unknown ref, unknown canonical URI and duplicate conflict are binding errors, never a default Schema.
- A registry MAY be assembled from pinned Owner/Provider package Schemas and fixture-local Schemas, but the origin of every entry is explicit.

### 7.3 SchemaResolver

~~~python
class SchemaResolver(Protocol):
    def resolve(self, ref: SchemaRef) -> SchemaDefinition: ...

    def validate(self, ref: SchemaRef, value: object) -> ValidationResult: ...

    def field_schema(self, ref: SchemaRef, path: tuple[str, ...]) -> SchemaRef | None: ...
~~~

The v0.1 implementation is `RegistrySchemaResolver(registry)`, constructed inside `validate_skill`/`register_skill` from `NodeSkillContract.schema_registry`. It performs:

- exact ref resolution;
- structural validation for the JSON Schema subset used by v0.1: `type`, `properties`, `required`, `additionalProperties`, `enum`, `const`, `items`, `minimum`, `maximum`, `minLength`, `maxLength`, `pattern`, `oneOf`, `anyOf`, `$ref` within the same registry;
- declaration of which paths are closed and which are open/generic;
- refinement checks for fixture-only Predicate Schemas (Section 7.6).

A `SchemaResolver` snapshot is immutable for the Run. `run_nodes` does not accept a caller-supplied resolver that could differ from the one recorded in `RegisteredSkill`.

### 7.4 Capability input and output Schemas

`CapabilityBinding` is the single per-Capability metadata object:

~~~python
class CapabilityEffect(StrEnum):
    READ = "READ"
    MUTATION = "MUTATION"


@dataclass(frozen=True)
class CapabilityBinding:
    alias: str
    capability: Capability
    effect: CapabilityEffect
    input_schema: SchemaRef
    output_schema: SchemaRef
    evidence_guarantees: tuple[str, ...]
    receipt_required: bool
    mutation_key_fields: tuple[str, ...] | None
~~~

Rules:

- `effect` MUST agree with `Capability.mutation`: `READ` iff `mutation is False`, `MUTATION` iff `mutation is True`.
- `input_schema` and `output_schema` are exact canonical refs. They are not optional.
- `evidence_guarantees` lists the Host guarantees the Capability may produce. A Predicate Evidence slot naming a guarantee not listed here is a binding error.
- `receipt_required` is true for MUTATION and false for READ. A MUTATION with no verified Receipt/Commit Proof after possible dispatch is handled by the kernel, not silently accepted.
- `mutation_key_fields` is present for Owner MUTATION bindings according to the Owner contract; Runtime does not invent it.
- `ctx.use` derives READ versus MUTATION from this binding; the author never chooses a stage keyword.

### 7.5 Request Schema and contract identity

- `NodeSkillContract.request_schema` is an exact `SchemaRef` resolved before any Node executes.
- The Invocation request MUST be a JSON-object-compatible mapping. It is validated structurally against the request Schema. A dataclass instance is not accepted in Node mode; the Host adapter converts trusted typed ingress into a mapping before binding, or rejects the binding.
- `contract_id` is the SHA-256 over: event type, request SchemaRef + digest, each CapabilityBinding (alias, capability IDs, effect, input/output refs, guarantees, receipt requirement, mutation key fields), Predicate registry snapshot digest, goal PredicateRefs, `max_actions`, and SchemaRegistry digest.
- `ValidatedSkillModule.module_id` adds the source digest and grammar version. Any change to source, contract, registry or grammar changes the module identity.
- `RegisteredSkill` records both digests. `run_nodes` re-derives them and rejects a mismatch. There is no "close enough" version match.

### 7.6 Fixture-local Schemas and Predicate binding Schemas

A fixture may add `FIXTURE`-origin Schemas, for example:

- the MAS Create request Schema;
- the SC-context projection Schema that refines the Provider's generic `context` object;
- the three Predicate bindings Schemas.

Rules:

- `FIXTURE` `schema_id` values MUST start with `urn:ca-runtime-next:fixture:`. A fixture Schema cannot claim an Owner/Provider canonical URI.
- A refinement Schema MUST declare, in its own metadata block, the canonical SchemaRef it refines and the exact digest of that base. The resolver checks that the base resolves and the digest matches.
- A refinement MUST NOT remove a required property, change a property type incompatibly, relax a `const`/`enum`, or increase `additionalProperties`. It may add required fields and narrow types/enums. The resolver rejects a relaxing refinement.
- A Predicate `bindings_schema` is itself a `SchemaRef`. It may reference canonical Schemas and refinement Schemas. It MUST type every property that the evaluator consumes; a binding property whose value is an open object cannot be used for business PASS logic unless refined.
- Predicate Evidence slot `value_schema` MUST be the exact output Schema of the producing Capability, or a narrower refinement of it with the base digest recorded.
- Fixture Schemas, Predicate registries and Provider Host bindings are implementation artifacts. They MUST be materialized in the repository and hash-locked in the fixture lock before any acceptance is claimed; this design revision pins their IDs and semantics, not their final file blobs.

### 7.7 Validation order

For one `ctx.use(parent)` call:

1. The validator has already resolved `C.NAME` to the canonical `CapabilityBinding`.
2. The kernel re-checks that the binding's `Capability` is the same object declared in the contract and installed by the Host.
3. The kernel validates supplied keyword arguments against `input_schema` before dispatch. Missing required, extra, wrongly typed, unresolved `$ref` or unusable values fail closed and do not reach the Host.
4. The Host independently validates authorization, scope and arguments against its authoritative contract. Host may materialize Schema defaults and derive the mutation key.
5. The Host validates the Provider/Owner result against `output_schema` before returning it.
6. The kernel performs a defensive result-Schema check before exposing `UseResult.output`. If the Host returned a value that violates the exact output Schema, the Run is `UNRESOLVED` with `HOST_OUTPUT_INVALID`; for a MUTATION the verified MutationRecord/Receipt is preserved and no business output is exposed.
7. Static field accesses in source were already validated at step 1; runtime re-checks that any exposed field was declared.

## 8. Capability invocation and per-call result binding (P1-03)

### 8.1 Call identity

Every evaluation of `ctx.use(...)` allocates exactly one `call_id` from a Run-scoped monotonic sequence starting at 1:

- the id is allocated before any refusal or dispatch decision, so even a pre-dispatch refusal is traceable;
- a refused call does not consume Host action budget (Section 10.4);
- `call_id` is stable for the Run, never reused, and independent of Node names;
- the same id is passed to `HostPort.invoke` and to `HostPort.verify_evidence`;
- every `UseResult`, `CallRecord`, MutationRecord link, Receipt and VerifiedEvidence record can be resolved to that call id.

This corrects the legacy internal allocation `len(self._calls) + 1`, which could reuse an id after a failed call. The correction is part of the shared-kernel extraction (Section 9); it does not change Run outcomes, and existing tests that do not assert the defective sequence remain valid. A conformance test MUST assert `1, 2, 3, ...` across a failure-then-success sequence.

### 8.2 UseResult and CallRecord

~~~python
class DispatchState(StrEnum):
    NOT_DISPATCHED = "NOT_DISPATCHED"
    DISPATCHED = "DISPATCHED"
    PRESUMED_DISPATCHED = "PRESUMED_DISPATCHED"


@dataclass(frozen=True)
class VerifiedEvidence:
    ref: str
    guarantee: str
    capability: Capability
    call_id: int


@dataclass(frozen=True)
class CallRecord:
    call_id: int
    node_name: str
    capability: Capability
    effect: CapabilityEffect
    dispatch_state: DispatchState
    call_status: CallStatus
    commit_state: CommitState | None
    receipt_ref: str | None
    commit_proof: CommitProof | None
    mutation: MutationRecord | None
    prior_mutation: MutationRecord | None
    evidence: tuple[EvidenceRef, ...]
    reason: str | None
    arguments_digest: str       # RFC 8785 JCS SHA-256 of the dispatched arguments


class UseResult:
    """Read-only view over exactly one kernel CallRecord."""

    __slots__ = (...)
    # properties: call_id, capability, effect, call_status, dispatch_state,
    #             commit_state, receipt, commit_proof, mutation, prior_mutation,
    #             evidence, reason, output
    # business fields through __getattr__ only when output is available
~~~

Rules:

- `UseResult` is an identity-bearing view, not a value-equal DTO. Two calls with equal outputs are different results with different `call_id` values.
- `output` is `None` unless `call_status is CallStatus.OK`. For READ and for a COMMITTED MUTATION, it is a deep-copied, read-only view validated against `output_schema`.
- Business fields are available only through `output` and only under the static OK refinement. Direct framework names are reserved (Section 3.2).
- `evidence` is a tuple of Host `EvidenceRef` descriptors for an OK call. It is empty for non-OK calls and for calls whose Host reply carried evidence but no verified successful result. Evidence verification is lazy and exact (Section 8.5).
- `mutation` is the current call's `MutationRecord` only when a record was actually established for this call. It is `None` for READ, for a never-dispatched call, and for a deduplicated prior mutation.
- `prior_mutation` is set only for a Host deduplication/reconcile resolution that returns a prior verified record; it is distinct from `mutation`.
- `reason` is a stable machine-readable diagnostic string, not a business field.
- `arguments_digest` is recorded for audit; the raw argument values are not retained beyond the call in the Run record.

### 8.3 READ versus MUTATION

| Concern | READ | MUTATION |
|---|---|---|
| Dispatch route | Existing Observation semantics | Existing Operation semantics |
| `commit_state` | Always `None` | `COMMITTED` / `NOT_COMMITTED` / `OUTCOME_UNKNOWN` once dispatch is possible; `None` only when never dispatched |
| `receipt` / `commit_proof` | Always `None` | Verified Receipt + Commit Proof for known states; `None` for `OUTCOME_UNKNOWN` without proof |
| `MutationRecord` | Never | Only when dispatch is possible or a verified record exists |
| Observation epoch | Advances on a successful READ | A MUTATION dispatch advances the epoch before dispatch |
| Business output | Output Schema fields | Output Schema fields only on a verified `COMMITTED` + `OK` call |
| Action budget | Consumes one Skill action when dispatched | Consumes one Skill action when dispatched |
| Host guarantee | Evidence may be produced | Evidence and Receipt/Commit Proof may be produced |

A mutation is never represented as a READ and vice versa. `ctx.use` derives the effect from the canonical Capability; there is no author-supplied stage selector and no way to receive a mutation output without a verified COMMITTED state.

### 8.4 Receipt and CommitProof

~~~python
class ProofSource(StrEnum):
    CURRENT_DISPATCH = "CURRENT_DISPATCH"
    PRIOR_MUTATION = "PRIOR_MUTATION"


@dataclass(frozen=True)
class CommitProof:
    commit_state: CommitState     # COMMITTED or NOT_COMMITTED only
    receipt: Receipt
    invocation_id: str
    call_id: int
    owner_id: str
    capability_id: str
    source: ProofSource
~~~

Verification split:

- The Host owns authorization, actual dispatch, Owner proof collection, Receipt creation and Reconcile. The Host supplies a `MutationRecord` and `Receipt` in `HostResult` only when it can attest them.
- The kernel verifies the Receipt's structural binding to the exact Invocation, call, Owner and Capability, and constructs `CommitProof` only after that verification. A `CommitProof` instance therefore means "the kernel verified this receipt/state binding"; it is never supplied by Skill source or fabricated by an adapter.
- For `ProofSource.CURRENT_DISPATCH`: `receipt.invocation_id == invocation.id` and `receipt.call_id == call_id`.
- For `ProofSource.PRIOR_MUTATION`: `receipt` belongs to a prior attempt, and either `receipt.invocation_id != invocation.id` or `receipt.call_id < call_id`. The Host must also mark `dispatched=False` for the deduplicated call.
- `receipt.ref`, `receipt.invocation_id`, `receipt.owner_id` and `receipt.capability_id` are non-empty strings; `receipt.call_id` is a positive `int`; Owner and Capability IDs equal the canonical binding.
- `CommitState.OUTCOME_UNKNOWN` never has a `CommitProof`; uncertainty is not a proof of either state.
- A malformed, missing, foreign or mismatched receipt is a protocol failure: the kernel records/keeps `OUTCOME_UNKNOWN`, blocks the Run as `UNRESOLVED`, and never guesses `NOT_COMMITTED`.

### 8.5 Evidence verification

- `HostResult.evidence` is a tuple of `EvidenceRef(ref, guarantee)` descriptors supplied by the Host for the exact call.
- Verification is exact and lazy: when a Predicate Evidence slot is bound, the kernel calls `HostPort.verify_evidence(invocation, slot.capability, call_id, ref)`. Only the literal boolean `True` verifies; `False`, `None`, an exception or a malformed result means `EVIDENCE_UNAVAILABLE`.
- The verified result is a `VerifiedEvidence(ref, guarantee, capability, call_id)` recorded in the Predicate evaluation record. This is the traceability link from Predicate to call to Evidence.
- The guarantee must equal the slot's declared guarantee and be listed in the producing `CapabilityBinding.evidence_guarantees`.
- A missing, stale, foreign, unverifiable or non-matching Evidence item yields `Verdict.UNKNOWN` before the evaluator runs; it never yields PASS and never becomes a known business FAIL.
- Evidence verification never dispatches a Capability and never calls Reconcile.

### 8.6 Exact per-call state mapping

The following table is normative. "Blocker" is the blocker recorded by the kernel after the call; terminal mapping is in Section 10.

| Situation | dispatch_state | call_status | commit_state | mutation | receipt/proof | output | blocker |
|---|---|---|---|---|---|---|---|
| Run closed / blocker already set | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | existing blocker |
| Capability not declared/installed or alias mismatch | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:UNDECLARED_CAPABILITY` |
| Invalid arguments against input Schema | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:CAPABILITY_ARGUMENT_INVALID` |
| Action budget exhausted before dispatch | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:ACTION_BUDGET_EXCEEDED` |
| Host invoke raised or returned a non-HostResult, READ | `PRESUMED_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:HOST_READ_FAILED` |
| Host invoke raised or returned a non-HostResult, MUTATION | `PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | `MutationRecord(OUTCOME_UNKNOWN, None)` | none | none | `UNRESOLVED:HOST_DISPATCH_UNCERTAIN` |
| READ succeeds | `DISPATCHED` | `OK` | `None` | none | none | output | none; epoch advances |
| READ known pre-dispatch failure (`dispatched=False`) | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:<reason>` |
| READ post-dispatch FAILED | `DISPATCHED`/`PRESUMED_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:<reason>` |
| READ `OUTCOME_UNKNOWN` | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `None` | none | none | none | `UNRESOLVED:<reason>` |
| MUTATION denied before dispatch | `NOT_DISPATCHED` | `DENIED` | `None` | none | none | none | `SAFE_STOPPED:<reason>` |
| MUTATION known pre-dispatch failure (`dispatched=False`, no mutation proof) | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:<reason>` |
| MUTATION verified COMMITTED | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OK` | `COMMITTED` | current record | current receipt + `CommitProof` | output | none; epoch advanced before dispatch |
| MUTATION verified NOT_COMMITTED | `DISPATCHED`/`PRESUMED_DISPATCHED` | `FAILED` | `NOT_COMMITTED` | current record | current receipt + `CommitProof` | none | `FAILED:<reason>` |
| MUTATION `OUTCOME_UNKNOWN` | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | current record | receipt may be present; no proof | none | `UNRESOLVED:<reason>` |
| MUTATION proof missing after possible dispatch | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | `MutationRecord(OUTCOME_UNKNOWN, None)` | none | none | `UNRESOLVED:MUTATION_PROOF_UNAVAILABLE` |
| Deduplicated prior COMMITTED (`DUPLICATE_MUTATION`) | `NOT_DISPATCHED` | `FAILED` | `COMMITTED` | none | prior receipt + `CommitProof(PRIOR_MUTATION)` | none | `FAILED:DUPLICATE_MUTATION` |
| Deduplicated prior NOT_COMMITTED (`RETRY_REQUIRED`) | `NOT_DISPATCHED` | `FAILED` | `NOT_COMMITTED` | none | prior receipt + `CommitProof(PRIOR_MUTATION)` | none | `FAILED:RETRY_REQUIRED` |
| Prior pending/unknown mutation | `NOT_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | none | prior receipt may be present; no proof | none | `UNRESOLVED:MUTATION_PENDING` / `MUTATION_OUTCOME_UNKNOWN` |
| Invalid Host dispatch accounting | `PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` (mutation) | unknown record if no verified one | none | none | `UNRESOLVED:INVALID_HOST_DISPATCH_ACCOUNTING` |
| Host returned an output violating output Schema | as reported | `OUTCOME_UNKNOWN` | as verified | as verified | as verified | none | `UNRESOLVED:HOST_OUTPUT_INVALID` |

`PRESUMED_DISPATCHED` is the conservative accounting state when the Host did not prove either dispatch or non-dispatch (`HostResult.dispatched is None`). It counts as a dispatched action. `NOT_DISPATCHED` is used only when the Host explicitly marked `dispatched=False` for that call, or when the Runtime refused before calling the Host, or for a semantic pre-dispatch denial (Section 8.7).

### 8.7 DENIED, pre-dispatch FAILED and no-fabrication rules

- `DENIED` is a Host authorization/scope refusal before any requested external action is submitted. It has no `MutationRecord`, Receipt, Commit Proof, or business output. It is not `NOT_COMMITTED`.
- A `DENIED` Host result that carries `dispatched=True`, a mutation record, a prior mutation or Evidence is invalid accounting. The kernel records `OUTCOME_UNKNOWN`, blocks `UNRESOLVED` and does not expose the denial as a clean safe stop.
- A known pre-dispatch `FAILED` with `dispatched=False` and no mutation proof also has no `MutationRecord` and no commit state. It may be used as a known failure; a transport error, timeout, malformed response or missing dispatch flag is not that case.
- A `NOT_COMMITTED` state exists only with a current or prior verified Receipt and Commit Proof supplied by the Host. The Runtime never derives `NOT_COMMITTED` from an exception, a timeout, a missing response or Skill code.
- An `OUTCOME_UNKNOWN` mutation is uncertainty, not failure. It blocks the Run and retains any verified Receipt. It does not authorize retry and does not imply rollback.
- A non-OK call never exposes business output fields, even if the Host included an output value in its reply.
- A never-dispatched call never appears in `ExecutionOutcome.mutations`.

### 8.8 Repeated dispatch prohibition and deduplication

- After any blocker, every subsequent `ctx.use` returns `NOT_DISPATCHED`/`FAILED` with reason `RUN_BLOCKED`, does not call the Host, does not consume action budget and does not append a MutationRecord.
- A Node may not reach a Capability call after a terminal transfer; static analysis rejects executable source after a terminator, and the runtime runner cannot resume a returned Node.
- Host deduplication is resolved inside `HostPort.invoke` before external submission. The kernel does not submit a second identical mutation. A dedupe reply with `dispatched=False` and a valid prior Receipt is mapped as in Section 8.6; the action is refunded.
- No automatic retry exists in Node mode. A retry requires a new, explicitly requested and re-authorized Invocation with a new linked Receipt, outside this Run.
- Tests MUST assert both cases: runtime post-blocker non-dispatch and Host dedupe of an already-known mutation produce zero additional external mutation submissions.

### 8.9 Argument and result binding checks before the UseResult exists

In order, before any `UseResult` is visible to Skill code:

1. Canonical Capability identity check against the contract and installed set.
2. Effect/`Capability.mutation` consistency check.
3. Blocked/closed state and budget check.
4. Static and pre-dispatch input Schema check.
5. `HostPort.invoke` dispatch.
6. HostResult structural validation and Receipt/CommitProof binding verification.
7. MutationRecord and dispatch-accounting validation.
8. For OK results, defensive output Schema validation and read-only copy.
9. CallRecord commit and `UseResult` view publication.

Failure at steps 1-4 is a Runtime refusal (no Host call). Failure at steps 6-8 is a protocol failure that blocks the Run as described in Section 8.6.

### 8.10 Traceability invariants

Each of the following MUST be true for every Run and is tested:

1. `UseResult.call_id` equals the `CallRecord.call_id` in `RunResult.calls`.
2. A `UseResult.mutation` is the same record appended to `ExecutionOutcome.mutations` for that call.
3. A `UseResult.commit_proof` exists only when `commit_state` is `COMMITTED` or `NOT_COMMITTED`, and its `receipt` verifies against the call or the explicitly marked prior mutation.
4. Every `VerifiedEvidence.ref` in a Predicate record resolves to a `UseResult` whose `call_id`, `capability` and guarantee match.
5. A call with `dispatch_state is NOT_DISPATCHED` has no `mutation`, no `receipt`, no `commit_proof`, no `commit_state` and no `output`.
6. No `CallRecord` has `call_status is OK` and `commit_state is NOT_COMMITTED` for a mutation.
7. Re-running the same fixture with the same Host session creates zero additional mutation submissions.

## 9. Shared Runtime execution kernel (P1-04)

### 9.1 Decision: one kernel, two author adapters

v0.1 MUST NOT create a second simplified state machine for Node mode. The existing governed semantics are extracted from `ExecutionContext` into a private shared kernel:

~~~text
ca_runtime/
  model.py          existing public contract types (additive v0.1 fields only)
  _kernel.py        ExecutionKernel: governed state, dispatch, mutation/proof/evidence,
                    observation epoch, action budget, blocker, Goal gate, terminal outcome
  _predicate.py     PredicateEngine: binding validation, evaluator invocation, exception mapping
  runtime.py        legacy ExecutionContext + run_procedure adapters over _kernel/_predicate
  authoring.py      SkillSource, parse/validate/lower/register, NodeSkillContract, SchemaRegistry
  nodes.py          NodeExecutionContext + run_nodes adapter over _kernel/_predicate
~~~

`ExecutionKernel` and `PredicateEngine` are private. `ExecutionContext` and `NodeExecutionContext` are thin adapters that may differ in author-facing methods, result views and predicate contracts, but MUST delegate every governed state transition to the same kernel operations. There is no copy of `_call`, `_record_mutation`, `_verify_ref`, `_advance`, `_block`, `_goal_failure_reason` or `_finish` in the Node adapter.

The extraction MUST preserve the observable behavior of `run_procedure` except for the explicitly documented call-id correction in Section 8.1. Existing main tests remain the regression baseline.

### 9.2 Kernel state

The kernel owns exactly the following state for one Run:

~~~python
@dataclass(frozen=True)
class Blocker:
    status: RunStatus
    reason: str
    cause_call_id: int | None
    node_name: str | None


class ExecutionKernel:
    # construction
    def __init__(
        self,
        *,
        host: HostPort,
        invocation: Invocation,
        capabilities: tuple[Capability, ...],
        max_actions: int | None,
        goal_predicates: tuple[PredicateRef, ...],
        predicate_engine: PredicateEngine,
    ) -> None: ...

    # fixed state
    effective_action_budget: int
    action_budget: int                 # alias of effective_action_budget in RunResult
    invocation: Invocation             # with action_budget replaced by the effective value
    capabilities: tuple[Capability, ...]

    # mutable per-Run state (read-only accessors)
    actions_used: int
    call_sequence: int                 # last allocated call id; next is call_sequence + 1
    revision: int                      # Observation epoch / goal revision
    latest_observation_call_id: int | None
    blocker: Blocker | None
    closed: bool
    calls: tuple[CallRecord, ...]      # all allocated calls, including refusals
    mutations: tuple[MutationRecord, ...]
    prior_mutation: MutationRecord | None
    had_goal_pass: bool
    goal_passes: frozenset[PredicateRef]
~~~

State invariants:

- `revision` starts at 0. A MUTATION dispatch increments it before Host dispatch and clears `goal_passes` and `latest_observation_call_id`. A successful READ increments it after the call and clears `goal_passes`; a failed READ does not advance the revision.
- `goal_passes` contains only PredicateRefs that returned PASS in the current revision. A PASS from an earlier revision is stale and cannot satisfy the Goal gate.
- `blocker` is monotonic; it is never cleared. Priority is fixed in Section 10.1.
- `mutations` retains every MutationRecord created in the Run, including `OUTCOME_UNKNOWN`; it never retains a record for a never-dispatched call.
- `prior_mutation` retains the most recent verified prior mutation used for deduplication/reconcile, exactly as the legacy kernel does.
- `closed` becomes true only in `finish()`; calls and predicate evaluations after close are refused.

### 9.3 Kernel operations

~~~python
@dataclass(frozen=True)
class PredicateEvaluation:
    predicate_id: str
    phase: PredicatePhase
    verdict: Verdict
    reason: str | None
    verified_evidence: tuple[VerifiedEvidence, ...]
    revision: int
    goal_recorded: bool
    source: str    # EVALUATOR | CHECK_EXCEPTION | INVALID_BINDING | INVALID_RESULT


class ExecutionKernel:
    def dispatch(
        self,
        binding: CapabilityBinding,
        arguments: Mapping[str, object],
        *,
        node_name: str,
    ) -> CallRecord: ...

    def verify_evidence(
        self,
        call_id: int,
        capability: Capability,
        guarantee: str,
    ) -> VerifiedEvidence | None: ...

    def evaluate(
        self,
        contract: PredicateContract,
        bindings: Mapping[str, object],
        *,
        node_name: str,
        on_fail: RunStatus | None = None,
        on_unknown: RunStatus | None = None,
    ) -> PredicateEvaluation: ...

    def apply_predicate_evaluation(
        self,
        evaluation: PredicateEvaluation,
        *,
        goal: bool,
    ) -> Verdict: ...

    def block(
        self,
        status: RunStatus,
        reason: str,
        *,
        cause_call_id: int | None = None,
        node_name: str | None = None,
    ) -> None: ...

    def goal_failure_reason(self) -> str | None: ...

    def succeed(self) -> _NodeTerminal | None: ...
    def fail(self, reason: str) -> _NodeTerminal: ...
    def unknown(self, reason: str) -> _NodeTerminal: ...
    def stop(self) -> _NodeTerminal: ...

    def finish(
        self,
        terminal: _NodeTerminal | ExecutionOutcome | None = None,
    ) -> RunResult: ...
~~~

Contract of each operation:

- `dispatch` allocates a call id, performs all pre-dispatch checks, calls `HostPort.invoke`, validates `HostResult`, records MutationRecord/Receipt/CommitProof, updates action accounting and revision, creates `CallRecord`, and sets the blocker when the outcome is non-OK. It returns a complete `CallRecord` even for a refusal. It never raises for a governance outcome; malformed internal state is a protocol failure that blocks the Run.
- `verify_evidence` is the only path to `VerifiedEvidence`; it calls `HostPort.verify_evidence` with the exact invocation, capability, call id and evidence ref, and treats anything other than `True` as unverified.
- `evaluate` resolves the Predicate contract through the bound registry, validates bindings against `bindings_schema`, binds Evidence slots through `verify_evidence`, invokes the trusted evaluator through `PredicateEngine`, maps exceptions/results as in Section 11, and returns a `PredicateEvaluation` without mutating blocker state.
- `apply_predicate_evaluation` is the single state-mutating predicate step used by both adapters: it records the CheckRecord, applies the verdict-to-blocker mapping (or legacy explicit routes), and records a Goal pass only for a PASS on a Goal Predicate at the current revision.
- `succeed` returns `None` if the Run cannot succeed (blocker or Goal gate), otherwise issues a terminal success token. `fail`/`unknown`/`stop` issue the corresponding terminal tokens using the same blocker rules as the legacy kernel.
- `finish` closes the kernel and returns the existing `RunResult` fields plus call records and module identity (additive fields below).

`RunResult` receives the following additive fields; existing positional construction remains valid because defaults are appended:

~~~python
@dataclass(frozen=True)
class RunResult:
    outcome: ExecutionOutcome
    checks: tuple[CheckRecord, ...]
    nodes: tuple[NodeRecord, ...]
    actions_used: int
    action_budget: int
    calls: tuple[CallRecord, ...] = ()
    skill_module_id: str | None = None
~~~

`node_name`, `cause_call_id` and `skill_module_id` are audit fields; they do not affect governed status.

### 9.4 Ownership matrix

| Concern | Host | ExecutionKernel | Node runtime adapter | Skill author |
|---|---|---|---|---|
| Call dispatch | Authorizes, validates scope/arguments, dispatches, owns dedupe/Reconcile | Allocates call id, enforces blocker/budget/declared Capability, calls `HostPort.invoke`, maps result | Passes canonical binding + validated arguments; never calls HostPort | Calls `ctx.use(C.NAME, ...)` only |
| Mutation tracking | Produces verified MutationRecord/Receipt/proof; owns durable record | Verifies binding, stores one record per dispatched/possible mutation, retains prior mutation, maps commit state | Exposes `commit_state`/`commit_proof` on `UseResult` | May inspect metadata; cannot create or alter records |
| Receipt verification | Creates Receipt; attests Owner proof | Verifies structural binding to invocation/call/owner/capability; constructs `CommitProof` only after verification | Exposes verified view | No access to HostPort; cannot forge a receipt |
| Evidence verification | Supplies EvidenceRefs; verifies exact evidence via `verify_evidence` | Calls verification with exact call id/capability/guarantee; records `VerifiedEvidence` | Exposes evidence on `UseResult`; Predicate binding triggers verification | May bind a `UseResult` to a Predicate; cannot supply a raw evidence map |
| Observation epoch | No Runtime-visible role | Increments revision on mutation dispatch and successful READ; clears Goal passes; tracks latest observation | Enforces status-sensitive output reads at dereference | No epoch control |
| Action budget | Supplies positive Host budget; enforces authoritative ledger including Reconcile reads | Computes `min(Host, Skill)`, counts Skill dispatches, refunds only proven non-dispatch, refuses before dispatch | Same as legacy | No budget control |
| UNKNOWN | Reports uncertain dispatch/reconcile honestly | Preserves uncertainty, sets terminal blocker, prohibits further dispatch, never fabricates failure/commit | Can route to a terminal Node; cannot clear the blocker | `ctx.unknown()` is a terminal marker only |
| Reconcile | Owns exact-operation Reconcile using original Receipt; may consume internal budget | Accepts a reconciled result in the same call reply; blocks UNRESOLVED when still unresolved | Exposes outcome; never initiates Reconcile | No Reconcile API |
| Goal Predicate | No role beyond Evidence/Owner attestations | Resolves Goal refs, records PASS by revision, enforces stale/incomplete gate | `ctx.succeed()` requests the gate | Evaluates via `ctx.postcondition`; cannot set PASS directly |
| Terminal outcome | Supplies call/evidence facts | Owns blocker priority and terminal mapping; closes the Run once | Converts return tokens into kernel terminal decisions | `succeed/fail/unknown/stop` only |

### 9.5 Legacy and Node adapters

**Legacy adapter (`ExecutionContext` + `run_procedure`).**

- Keeps the existing public methods and `SkillContract` (`goal_checks`, `request_schema: type | None`).
- Converts each `Check` callable into a `PredicateContract`-like descriptor with identity = the callable object and no Evidence slots.
- Keeps observation-mode and evidence-map postconditions by mapping them to kernel `evaluate` with the same binding/verification rules.
- Keeps `@procedure`/`@node`/`@check` decorators and `run_procedure` signatures.
- Existing tests must pass unchanged except where they would assert the corrected call-id sequence; none currently do.

**Node adapter (`NodeExecutionContext` + `run_nodes`).**

- Exposes `input`, `subject`, `use`, `precondition`, `postcondition`, `next`, terminal methods and lowered private helpers.
- Accepts only a `RegisteredSkill`; it has no `ModuleType` path.
- Maps `CapabilityBinding`/`PredicateBinding` to the same kernel operations as the legacy adapter.
- `ctx.use` returns a `UseResult` view over the kernel `CallRecord`; legacy `observe`/`operation` return the existing `CallResult`.
- `ctx.next` and terminals return private tokens; the Node runner converts them to kernel terminal operations.

Neither adapter may implement a second `_block`, `_advance`, `_goal_failure_reason`, `_record_mutation`, `_valid_prior_mutation` or `_finish`. Code review MUST reject a Node adapter that copies those methods.

### 9.6 State-transition table shared by both adapters

| Event | actions_used | revision | latest observation | goal_passes | mutations | blocker |
|---|---|---|---|---|---|---|
| Run start | 0 | 0 | none | empty | empty | none |
| Pre-dispatch refusal | unchanged | unchanged | unchanged | unchanged | unchanged | set by refusal reason |
| READ dispatch attempt | +1 before Host call | unchanged | unchanged | unchanged | unchanged | none yet |
| READ OK | action kept | +1 after call | this call | cleared | unchanged | none |
| READ known non-dispatch (`dispatched=False`) | refunded | unchanged | unchanged | unchanged | unchanged | set per status |
| READ failure/unknown after dispatch | action kept | unchanged | unchanged | unchanged | unchanged | set per status |
| MUTATION dispatch attempt | +1 before Host call | +1 before Host call | cleared | cleared | unchanged | none yet |
| MUTATION COMMITTED | action kept | as advanced | cleared | cleared | append record | none |
| MUTATION NOT_COMMITTED | action kept | as advanced | cleared | cleared | append record | `FAILED` |
| MUTATION OUTCOME_UNKNOWN | action kept | as advanced | cleared | cleared | append unknown record | `UNRESOLVED` |
| MUTATION dedupe (`dispatched=False`) | refunded | unchanged (no new dispatch) | unchanged | unchanged | unchanged (prior record retained) | `FAILED` |
| Predicate PASS | unchanged | unchanged | unchanged | add Goal ref if Goal | unchanged | none |
| Predicate FAIL | unchanged | unchanged | unchanged | unchanged | unchanged | `FAILED` (or legacy route) |
| Predicate UNKNOWN | unchanged | unchanged | unchanged | unchanged | unchanged | `UNRESOLVED` (or legacy route) |
| Terminal success | unchanged | unchanged | unchanged | unchanged | unchanged | none; outcome SUCCEEDED only if gate passes |
| Terminal fail/unknown/stop | unchanged | unchanged | unchanged | unchanged | unchanged | as recorded |

The kernel MUST also reject any dispatch after `closed` or after a blocker, before touching the Host or action counter.

### 9.7 Kernel conformance obligations

Implementation is not accepted until all of the following pass:

1. A kernel unit test suite drives the transition table directly with a Fake Host: every row of Section 8.6 and Section 9.6 is asserted.
2. A legacy-vs-Node conformance test drives an equivalent scenario through `run_procedure` and `run_nodes` and asserts the same sequence of call statuses, dispatch states, commit states, mutation records, action counts, blocker status/reason and terminal outcome (modulo author-facing names).
3. A source scan/CI check proves the Node adapter does not define a private copy of the governed methods listed in Section 9.5.
4. The existing `run_procedure` tests still pass = the extraction did not change legacy semantics.
5. The call-id conformance test proves monotonic `1..N` IDs across refusals, failures and successes.
6. A Fake Host that records invocations proves a blocker prevents a second dispatch and that dedupe never submits twice.

### 9.8 Reconcile flow in the shared kernel

Reconcile is Host-internal and is not a `HostPort` method exposed to Runtime:

1. The kernel dispatches a MUTATION with the original correlation Receipt known to the Host.
2. Before returning, the Host MAY reconcile the exact operation/Receipt using its authorization and internal budget. Host-owned Reconcile READs consume the same effective action budget in the Host's authoritative ledger; they are not counted in `RunResult.actions_used`.
3. `COMMITTED` resolved before the reply: Host returns `OK` with a verified `MutationRecord(COMMITTED, Receipt)`; the kernel accepts it as the outcome of the original operation and the Run may continue.
4. `NOT_COMMITTED` resolved before the reply: Host returns `FAILED` with a verified `MutationRecord(NOT_COMMITTED, Receipt)`; the kernel blocks `FAILED`. No automatic retry is authorized.
5. Still unknown: Host returns `OUTCOME_UNKNOWN` with whatever receipt/uncertainty it can attest; the kernel blocks `UNRESOLVED` and the Run closes. Later Host reconciliation updates the Host record but does not rewrite the completed Run.
6. A retry requires a new, explicitly requested and re-authorized Invocation with `retry_of_receipt_ref` set to the original Receipt. The retry creates a new linked Receipt. That flow is outside Node-mode Runtime.
7. `ctx.unknown()` never initiates Reconcile and never authorizes a retry. It is only a terminal marker after the Host/Runtime boundary has established uncertainty.

## 10. UNKNOWN, Goal PASS and terminal outcomes

### 10.1 Blocker priority

The kernel preserves the existing priority exactly:

| Priority | RunStatus | Numeric rank |
|---|---|---:|
| highest override | `UNRESOLVED` | 2 |
| middle | `SAFE_STOPPED` | 1 |
| lowest | `FAILED` | 0 |

When `block()` is called again, a status with a higher rank replaces the recorded blocker; an equal or lower rank does not replace it. The recorded reason and cause call follow the winning blocker. This means a later `OUTCOME_UNKNOWN` can override an earlier known `FAILED`, but a later `FAILED` cannot hide an earlier `UNRESOLVED`. Tests must assert the existing behavior; the Node adapter must not redefine it.

`SUCCEEDED` is never a blocker. It is issued only by `succeed()` after the Goal gate.

### 10.2 UNKNOWN semantics

- `OUTCOME_UNKNOWN` means "the Runtime cannot prove either commit or non-commit". It is a terminal Run blocker.
- After an `OUTCOME_UNKNOWN` call result or a `Verdict.UNKNOWN` Predicate, every further `ctx.use` returns `NOT_DISPATCHED`/`FAILED` with `RUN_BLOCKED`; no Host dispatch occurs.
- The Node may still execute a terminal Node; the terminal mapping is `RunStatus.UNRESOLVED` unless the blocker priority was already higher and not overridden.
- `ctx.unknown(reason)` sets an `UNRESOLVED` blocker and returns a terminal token. It does not call Reconcile, retry, fabricate a receipt, or claim rollback.
- A verified `NOT_COMMITTED` result is `FAILED`, not `UNKNOWN`. The reverse is also forbidden: an exception, timeout or missing reply never becomes `NOT_COMMITTED`.
- A READ business status such as `UNAVAILABLE` is not a Runtime call failure. The call remains `OK`; the business meaning is decided by a Predicate.
- The Run never converts UNKNOWN to PASS, never treats a stale Goal PASS as current, and never reports `SUCCEEDED` with an unresolved mutation.

### 10.3 Goal PASS determination

A Goal Predicate PASS is valid only when all of the following hold:

1. The `PredicateRef` is in `NodeSkillContract.goal_predicates` and resolves to a `POSTCONDITION` contract.
2. `ctx.postcondition()` returned `Verdict.PASS` from the bound evaluator.
3. The evaluation occurred in the current `revision`.
4. The kernel recorded the PASS in `goal_passes` for this Run.
5. No later MUTATION dispatch or successful READ advanced the revision and cleared the pass.
6. The Run has no blocker and every other Goal Predicate also has a current PASS.

`ctx.succeed()` returns `SUCCEEDED` only when `goal_failure_reason()` is `None`; otherwise it terminates as `FAILED` with:

- `INCOMPLETE_GOAL_CHECKS` when no Goal has ever passed and at least one is missing;
- `STALE_GOAL_CHECK` when a Goal passed earlier but was invalidated by a later revision;
- `STALE_GOAL_CHECK` when the issued success token belongs to an older revision.

Terminal mapping:

| Requested terminal | Blocker state | Final RunStatus |
|---|---|---|
| `ctx.succeed()` | no blocker, Goal gate passes | `SUCCEEDED` |
| `ctx.succeed()` | blocker exists | blocker status |
| `ctx.succeed()` | no blocker, Goal gate fails | `FAILED` with `INCOMPLETE_GOAL_CHECKS` / `STALE_GOAL_CHECK` |
| `ctx.fail(reason)` | sets `FAILED` | `FAILED` |
| `ctx.unknown(reason)` | sets `UNRESOLVED` | `UNRESOLVED` |
| `ctx.stop()` | recorded blocker | recorded blocker status |
| `ctx.stop()` | no blocker | `FAILED:STOP_WITHOUT_BLOCKER` |
| Node falls off end | runtime records `FAILED:NODE_RETURNED_WITHOUT_TRANSFER` | `FAILED` |
| Node exception | runtime records `FAILED:NODE_EXCEPTION` | `FAILED` |

A `FAILED` or `UNRESOLVED` Run still retains every verified MutationRecord, Receipt and Evidence reference created before termination. It never implies rollback.

### 10.4 Action budget (P2-01)

The action budget rule is fixed as follows:

- `Invocation.action_budget` MUST be a positive `int`, enforced by `HostPort` and checked by `run_nodes`/`run_procedure`; `bool` is not accepted as an `int`.
- `NodeSkillContract.max_actions` MUST be `None` or a positive `int`; invalid values are `BINDING_ERROR` before the Run starts.
- The effective ceiling is exactly:

~~~text
effective = invocation.action_budget                    if max_actions is None
effective = min(invocation.action_budget, max_actions)  otherwise
~~~

- The effective value is passed to the Host in the invocation used by `HostPort.invoke` and recorded in `RunResult.action_budget`.
- The Host budget remains authoritative. The Host MUST enforce the same effective ceiling across Skill-originated dispatches and Host-started Reconcile READs; internal Reconcile reads consume the Host ledger but are not counted in `RunResult.actions_used`.
- One Skill-originated dispatch attempt consumes one action before `HostPort.invoke`. The action is refunded only when the Host explicitly returns `dispatched=False`.
- A pre-dispatch Runtime refusal (blocked Run, invalid Capability, invalid arguments, exhausted budget) consumes no action and calls no Host.
- A `DENIED` result is a semantic pre-dispatch denial and has no mutation; refund follows the `dispatched` flag exactly as above (only an explicit `False` refunds).
- `RunResult.actions_used` counts Skill-originated dispatches only, after refunds. `RunResult.action_budget` is the effective ceiling.
- Tests must cover: Host-only budget, Skill-only ceiling, both with Skill lower, both with Host lower, exhaustion before Host dispatch, `dispatched=False` refund, Host Reconcile reading the same shared ceiling, and no double counting of internal reads.

## 11. Predicate exception mapping and status refinement (P2-02)

### 11.1 Preserved legacy mapping

The existing Runtime mapping is preserved exactly:

| Predicate evaluator outcome | Verdict | Reason | Default blocker | Notes |
|---|---|---|---|---|
| Returns `Verdict.PASS` | `PASS` | none | none | Goal pass if a Goal ref at this revision |
| Returns `Verdict.FAIL` | `FAIL` | `CHECK_FAILED` | `FAILED` | Legacy explicit `on_fail` may choose a non-success route |
| Returns `Verdict.UNKNOWN` | `UNKNOWN` | `CHECK_UNKNOWN` | `UNRESOLVED` | Legacy explicit `on_unknown` may choose a non-success route |
| Raises any exception | `UNKNOWN` | `CHECK_EXCEPTION` | `UNRESOLVED` | Never PASS, never a business FAIL; evidence already verified is retained |
| Returns `bool`, `None`, a string or any non-`Verdict` value | invalid | `INVALID_CHECK_RESULT` | `FAILED` | Explicit protocol failure, not UNKNOWN |
| Binding input invalid (missing/extra/type/evidence) | invalid | `INVALID_PREDICATE_BINDING` / `EVIDENCE_UNAVAILABLE` | `FAILED` for invalid binding; `UNRESOLVED` for unavailable evidence | Evidence unavailability keeps uncertainty |
| Predicate alias/phase/registry invalid | invalid | `PREDICATE_*` binding error | `FAILED` | Static validation rejects it before execution; runtime backstop fails closed |

The Node adapter MUST use this mapping. In particular, it MUST NOT turn an evaluator exception into `Verdict.FAIL`, `PASS`, `NOT_COMMITTED`, or a known business result. Evidence that was already verified remains traceable in the evaluation record even when the evaluator raised.

### 11.2 Evidence-unavailable versus evaluator-exception

These are different uncertainties:

- Missing, stale, foreign or unverifiable Evidence yields `Verdict.UNKNOWN` with `EVIDENCE_UNAVAILABLE` before the evaluator runs; the Run is `UNRESOLVED`.
- A verified Evidence set followed by an evaluator exception yields `Verdict.UNKNOWN` with `CHECK_EXCEPTION`; the Run is `UNRESOLVED`.
- A malformed binding shape (a raw mapping where a `UseResult` is required, a wrong Capability, a duplicate slot) is an author/protocol error and fails closed as `FAILED`; it is not an uncertainty.

The distinction is observable and tested. Node authors route both UNKNOWN cases to the same unresolved terminal Node in v0.1; the reason codes differ for diagnostics.

### 11.3 No coercion after a blocker

Once a Predicate sets a blocker, a later Predicate or terminal call cannot clear it. A later PASS does not make the Run successful; a later FAILED cannot override an earlier UNRESOLVED because of the blocker priority. The only continuation is a terminal Node.

## 12. AST v0.1 grammar: allow and deny

### 12.1 Closed allowlist

The validator uses a closed allowlist. Any AST node not listed below is rejected with a source-located diagnostic before the Skill is invoked.

| Area | Allowed in v0.1 | Rejected in v0.1 |
|---|---|---|
| Module | Optional module docstring; exact approved imports; top-level `@node` functions | Executable module statements, classes, nested definitions, dynamic registration, module constants |
| Imports | `from ca_runtime import node, CallStatus, CommitState, Verdict`; `from contract import C, P` | All other modules, wildcard imports, aliases, relative imports, function-local imports, `__import__` |
| Functions | Top-level `@node`; exactly one positional `ctx` parameter; no return annotation required | Other decorators, stacked decorators, decorator arguments, defaults, `*args`, `**kwargs`, positional-only, nested functions, lambdas, async |
| Assignment | One simple name target; direct `ctx.use`, `ctx.precondition`, `ctx.postcondition` result assignment; one assignment per name | Chained, augmented, destructuring, aliasing, `del`, `global`, `nonlocal`, walrus, annotated assignment |
| Statements | Assignment, standalone intrinsic call statement, `if / elif / else` | `return`, `raise`, `assert`, `pass`, `break`, `continue`, `try`, `except`, `finally`, `with`, loops, `match`, async, `yield` |
| Expressions | Constants; local names; `ctx.input` and declared request fields; `ctx.subject`; approved output references; `C.NAME`/`P.NAME`; arithmetic `+ - * // %`; comparisons `is`, `is not`, `==`, `!=`, `<`, `<=`, `>`, `>=`; boolean `and/or/not`; unary `+/-`; tuple/list/dict literals; literal-key subscripts | Comprehensions, generators, lambdas, f-strings and all string formatting, slices, star expressions, dynamic attributes, arbitrary object construction, set literals, named expressions |
| Calls | Direct `ctx.use`, `ctx.precondition`, `ctx.postcondition`, `ctx.next`, `ctx.succeed`, `ctx.fail`, `ctx.unknown`, `ctx.stop` | Arbitrary function/method calls, callbacks, `getattr`, `setattr`, `vars`, `locals`, `globals`, `eval`, `exec`, `compile`, `open`, subprocess, network, filesystem |
| Control targets | Direct Node symbol declared in the same source | String targets, computed targets, aliases, imported Nodes, runtime registration |
| Data references | Local binding names and `node_name.binding.field` validated against Schema and dominance | Missing/non-dominating binding, unknown field, open-object field without refinement, writes to Node outputs, access before producer execution |

### 12.2 Exact additional rules

- `ctx.use()` arguments are keyword-only and statically named; no unpacking, positional arguments or `**kwargs`.
- `is` and `is not` are allowed only for canonical enum members and the `None` literal. All other equality/order comparisons use `==`, `!=`, `<`, `<=`, `>`, `>=`.
- `ctx.next()` and terminal calls are direct standalone statements only.
- `ctx.next()` target is a direct Node name, not a string or expression.
- `ctx.use()` result assignment is one direct call to one simple name.
- Predicate and Capability references are direct attributes of `C`/`P`; no dynamic indexing.
- Mapping subscripts use a literal string or integer key only.
- Calls in branch conditions are rejected. Branch conditions use already-bound values and pure operators.
- Node-authored `return` is rejected; internal returns exist only in lowered code.
- Any attempt to intercept transfer with exception handling or a context manager is rejected before execution.
- String literals may be used as constants, reason codes and Schema values; string formatting and concatenation are not expression forms. A reason argument must be a string literal or a previously bound string value.

### 12.3 Structural bounds versus execution bounds (P2-03)

The parser enforces bounded source structure:

| Bound | Limit | Purpose |
|---|---:|---|
| Source bytes | 131,072 (128 KiB) | Bound loader/parser memory |
| Source lines | 4,096 | Bound diagnostics and location work |
| AST nodes | 10,000 | Bound validator traversal |
| AST depth | 64 | Bound recursion in the validator |
| Declared Nodes | 128 | Bound graph and `.pyi` work |
| Capture assignments | 256 | Bound dataflow and binding store |
| Predicate call sites | 512 | Bound predicate binding work |
| Node transitions (static edges) | 1,024 | Bound graph size |

These bounds are authoring/validation controls. They do **not** bound CPU time or memory during execution:

- v0.1 has no opcode counter, wall-clock timeout, memory quota or interpreter step budget.
- Arithmetic, comparison, collection literal construction and Schema validation run at Python speed over Host-supplied values.
- A Host may return very large request or output values; ingress/value limits, if any, belong to Host adapters and are outside Runtime.
- The acyclic Node graph bounds the number of Node transitions, not the cost of any one expression or Predicate evaluator.
- The action budget bounds only Capability dispatch and Host-started Reconcile reads, not local Python work.

Therefore v0.1 MUST NOT claim "bounded execution", "safe execution of untrusted code", "CPU/memory isolation" or "denial-of-service resistance" from AST validation. If such a guarantee is required, a separate design must add either an instrumented interpreter with step/value accounting or an OS/process isolation boundary.

### 12.4 Trust model

- v0.1 executes only trusted, reviewed Skill source. The AST allowlist is an authoring correctness control and a defense-in-depth measure, not a security sandbox.
- Untrusted or arbitrary LLM-generated Python MUST NOT execute in the Runtime process. It requires a separately designed OS/process isolation boundary, resource limits and an explicit trust decision.
- Predicate evaluators are trusted package code; they are not sandboxed either.
- The HostPort boundary remains the only path for external effects. The grammar forbids direct I/O, but process-level isolation is still absent.
- The minimal builtins namespace in the lowered module reduces accidental capability but MUST NOT be described as a sandbox.

### 12.5 Diagnostics and fail-closed behavior

Every rejected construct produces a `Diagnostic` with code, message and source span. The validator collects all source-locatable errors it can safely report, then raises `SkillValidationError` once. It never partially registers a Node table, never executes a partially validated module, and never downgrades a static error to a runtime branch. `run_nodes` additionally fails closed on any mismatch between the registered artifact and the supplied contract, Host or Invocation.

## 13. MAS Create Fake Host acceptance fixture (P2-04)

### 13.1 Boundary and artifact pins

The fixture is a deterministic authoring/Runtime acceptance case. It does not import or execute the current YAML E2E, modify ca-skills #105, call live MAS HTTP endpoints, or claim real 5GC integration. All Owner and Provider behavior is simulated by a Fake Host that implements the real `HostPort` and is driven through the real parser, validator, lowerer, register step and kernel.

| Source | Immutable identity | Use and qualification |
|---|---|---|
| Owner MAS contract package | `env-openamsm` tag `owner-mas-1.6.0`; source commit `989e064cc02d4851d1e334a226bbcfd37524d5a3`; publication digest `sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b`; ZIP SHA256 `a4d5272b8a71ca673293eb837834d588465cb5b6a7e8279da5f4f2a68a99d027`; `capability-contracts.yaml` Git blob `0eed9565c0de77f2b99bac1ff2940c7a72aa43a6`; `evidence-guarantees.yaml` within the same package | Published Owner 1.6.0 package; 22 public Capability/Callable pairs; exact source for the 13 Owner Capability/Callable mappings, output fields and Evidence guarantees |
| Provider catalog snapshot | `ca-client-tools` commit `5ba1f490b2364f0216937b9ab78cc8b0400f506f`; `contracts/provider-bindings/v3/provider-bindings.yaml`, Git blob `59ec5aa56fd1623008f566912e40296460efe55e` | Pinned source snapshot of Provider catalog v3. Candidate/private catalog; not a claim that Provider 3.0.0 was released |
| NAS Decode output Schema | Same Provider commit; `contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json`, Git blob `743c09ca12f4bb6c5024f205fd0f1b266aab914a`; `$id` `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3` | Exact typed Decode output consumed by the fixture |
| NAS Decode query Schema | Same Provider commit; `.../codec/nas-5gsm-decode-query.schema.json`, `$id` `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-query:v3` | Intentionally empty; raw N1 material stays in the Host private artifact slot |
| MAS Context read query Schema | Same Provider commit; `.../mas-context-read-query.schema.yaml`, Git blob `de0a742fc9b5d69c206e8d42f72281d1dea9f902`; `$id` `urn:wtlab:ca-client-tools:openamsm:mas-context-read-query:v1` | Exact Context READ query |
| MAS Context result Schema | Same Provider commit; `.../mas-context-result.schema.yaml`, Git blob `2f31385c263c97a107d10ad3375c090a5cccfa64`; `$id` `urn:wtlab:ca-client-tools:openamsm:mas-context-result:v1` | Exact Context READ output; `context` is intentionally `object` |

The Owner release package digest is the immutable artifact identity. Provider v3 is pinned to a source commit and Git blob identities because the catalog is a candidate/private source snapshot; every report MUST call it a pinned source snapshot, not a released package. The closed/superseded ca-schemas PR #2 is not an input and is not cited as a published Schema release.

The 13 Owner input/output Schema refs used by the fixture are, with version `2`:

| Callable | Input SchemaRef | Output SchemaRef |
|---|---|---|
| `SC.VALIDATE_SUBSCRIPTION` | `urn:openamsm:mas:v2:sc-validate_subscription-input` | `urn:openamsm:mas:v2:sc-validate_subscription-output` |
| `SAA.SECONDARY_AUTH` | `urn:openamsm:mas:v2:saa-secondary_auth-input` | `urn:openamsm:mas:v2:saa-secondary_auth-output` |
| `SC.CREATE_SM_CONTEXT` | `urn:openamsm:mas:v2:sc-create_sm_context-input` | `urn:openamsm:mas:v2:sc-create_sm_context-output` |
| `SC.REGISTER_UECM` | `urn:openamsm:mas:v2:sc-register_uecm-input` | `urn:openamsm:mas:v2:sc-register_uecm-output` |
| `PA.CREATE_SM_POLICY` | `urn:openamsm:mas:v2:pa-create_sm_policy-input` | `urn:openamsm:mas:v2:pa-create_sm_policy-output` |
| `UPS.DECIDE_ANCHOR` | `urn:openamsm:mas:v2:ups-decide_anchor-input` | `urn:openamsm:mas:v2:ups-decide_anchor-output` |
| `IAM.ALLOCATE_ADDRESS` | `urn:openamsm:mas:v2:iam-allocate_address-input` | `urn:openamsm:mas:v2:iam-allocate_address-output` |
| `PA.UPDATE_SM_POLICY` | `urn:openamsm:mas:v2:pa-update_sm_policy-input` | `urn:openamsm:mas:v2:pa-update_sm_policy-output` |
| `CA.CREATE_CHARGING` | `urn:openamsm:mas:v2:ca-create_charging-input` | `urn:openamsm:mas:v2:ca-create_charging-output` |
| `UPN.CREATE_UP_SESSION` | `urn:openamsm:mas:v2:upn-create_up_session-input` | `urn:openamsm:mas:v2:upn-create_up_session-output` |
| `SSM.SIGNAL_UE_AN` | `urn:openamsm:mas:v2:ssm-signal_ue_an-input` | `urn:openamsm:mas:v2:ssm-signal_ue_an-output` |
| `UPN.MODIFY_UP_SESSION` | `urn:openamsm:mas:v2:upn-modify_up_session-input` | `urn:openamsm:mas:v2:upn-modify_up_session-output` |
| `SE.EMIT_EVENTS` | `urn:openamsm:mas:v2:se-emit_events-input` | `urn:openamsm:mas:v2:se-emit_events-output` |

### 13.2 Fixture-local contracts

The fixture uses a deliberately small test-only binding and Predicate registry. These are acceptance-fixture contracts, not claims that Provider v3 publishes CA Capability IDs or Evidence guarantees. The two Provider Capability IDs and Evidence guarantees are Host-side test bindings; Provider v3 publishes backend Callable bindings and artifact slots, not a CapabilityContracts grant.

| Fixture contract | Exact identity and behavior |
|---|---|
| Provider NAS Decode fixture Capability binding | alias `PROTOCOL_NAS_5GSM_DECODE`; owner/provider `ca-client-tools.sbi`; capability `protocol.nas.5gsm.decode`; Callable `ca-client-tools.codec.nas.5gsm.decode`; effect READ; input query Schema `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-query:v3`; output `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3`; Host guarantee `nas.5gsm.decode-qualified` |
| Provider MAS Context READ fixture Capability binding | alias `MAS_CONTEXT_READ`; owner/provider `ca-client-tools.sbi`; capability `openamsm.smf.mas.context.read`; Callable `ca-client-tools.openamsm.smf.mas.context.read`; effect READ; input `urn:wtlab:ca-client-tools:openamsm:mas-context-read-query:v1`; output `urn:wtlab:ca-client-tools:openamsm:mas-context-result:v1`; Host guarantee `mas.context-read` |
| Owner Capability bindings | 13 aliases `MAS_*` mapped to the exact Owner 1.6.0 Capability objects in Section 13.4 order; each input/output SchemaRef from Section 13.1; effect MUTATION; `receipt_required=True`; Evidence guarantee from Section 13.4 |
| Fixture request Schema | `urn:ca-runtime-next:fixture:mas-create-request:v1`; object with `additionalProperties: false`; required `supi` (string, `^imsi-[0-9]{1,15}$`), `pduSessionId` (integer 1..15), `dnn` (string), `sNssai` (object `sst` integer, optional `sd` 6-char string), `pduSessionType` (const `IPV4`) |
| SC-context projection Schema | `urn:ca-runtime-next:fixture:mas-sc-context-projection:v1`; refines `urn:wtlab:ca-client-tools:openamsm:mas-context-result:v1` by requiring `masId: SC`, `status: AVAILABLE`, `context.lifecycle: ESTABLISHED`; records the base Schema digest; does not relax the Provider Schema |
| Request-admitted Predicate bindings Schema | `urn:ca-runtime-next:fixture:mas-create-request-admitted-bindings:v1`; property `request` references the fixture request Schema |
| NAS-qualified Predicate bindings Schema | `urn:ca-runtime-next:fixture:nas-5gsm-create-request-qualified-bindings:v1`; properties `request` (fixture request Schema) and `decoded` (NAS Decode output Schema); Evidence slot `decoded` |
| SM-context-established Predicate bindings Schema | `urn:ca-runtime-next:fixture:mas-sm-context-established-bindings:v1`; property `context` references the SC-context projection Schema; Evidence slot `context` uses the Provider result Schema as `value_schema` and the projection as the Predicate binding type |
| `P.MAS_CREATE_REQUEST_ADMITTED` | `test.mas.pdu-session.create.request-admitted`; PRECONDITION; no Evidence slots; evaluator validates the request fields and returns PASS/FAIL only |
| `P.NAS_5GSM_CREATE_REQUEST_QUALIFIED` | `test.mas.nas-5gsm.create-request-qualified`; POSTCONDITION; Evidence slot `decoded` from the NAS Decode Capability with guarantee `nas.5gsm.decode-qualified`; PASS/FAIL/UNKNOWN behavior in Section 13.8 |
| `P.MAS_SM_CONTEXT_ESTABLISHED` | `test.mas.sm-context.established`; POSTCONDITION and the sole Goal Predicate; Evidence slot `context` from the MAS Context READ Capability with guarantee `mas.context-read`; evaluates SC / AVAILABLE / ESTABLISHED |

The fixture-local request Schema, Provider Host Capability bindings, Predicate registry and projection Schema MUST be committed to the repository and their exact blob identities added to a fixture lock file before any acceptance is claimed. This design revision fixes their IDs, structure, phases, Evidence slots and expected verdicts; it does not create the files. A fixture run MUST fail if a pin changes, a required artifact cannot be resolved, or a fixture definition attempts to replace a published Owner/Provider Schema.

### 13.3 Pinned request vector and invocation

~~~python
Invocation(
    id="mas-create-node-run-1",
    event_type="pdu_session.create",
    request={
        "supi": "imsi-001010000000001",
        "pduSessionId": 10,
        "dnn": "internet",
        "sNssai": {"sst": 1, "sd": "010203"},
        "pduSessionType": "IPV4",
    },
    subject=Subject("imsi-001010000000001"),
    action_budget=20,
)
NodeSkillContract(
    event_type="pdu_session.create",
    request_schema=SchemaRef("urn:ca-runtime-next:fixture:mas-create-request:v1", "1"),
    capabilities=(...13 Owner + 2 Provider bindings...),
    predicate_registry=(...3 fixture Predicates...),
    goal_predicates=(PredicateRef("test.mas.sm-context.established"),),
    max_actions=16,
    schema_registry=(...pinned Owner/Provider + fixture Schemas...),
    contract_id="<sha256 recorded by the fixture lock>",
)
~~~

Effective action budget is `min(20, 16) = 16`. The happy path uses 15 Skill-originated actions and no Host-internal Reconcile READ.

### 13.4 Exact Node and Capability order

The happy-path graph has exactly these 16 Nodes in this order, with exactly 15 Capability calls (13 Owner MUTATION + 2 Provider READ):

| # | Node | C alias | P alias | Effect | Capability ID | Callable ID | Evidence guarantee |
|---:|---|---|---|---|---|---|---|
| 1 | `admit_request` | - | `MAS_CREATE_REQUEST_ADMITTED` | Predicate | - | - | - |
| 2 | `decode_n1` | `PROTOCOL_NAS_5GSM_DECODE` | `NAS_5GSM_CREATE_REQUEST_QUALIFIED` | Provider READ | `protocol.nas.5gsm.decode` | `ca-client-tools.codec.nas.5gsm.decode` | `nas.5gsm.decode-qualified` |
| 3 | `validate_subscription` | `MAS_SC_VALIDATE_SUBSCRIPTION` | - | Owner MUTATION | `mas.sc.subscription.validate` | `SC.VALIDATE_SUBSCRIPTION` | `sc.subscription-validated` |
| 4 | `secondary_auth` | `MAS_SAA_SECONDARY_AUTH` | - | Owner MUTATION | `mas.saa.secondary.auth` | `SAA.SECONDARY_AUTH` | `saa.secondary-auth-disposition` |
| 5 | `create_context` | `MAS_SC_CREATE_SM_CONTEXT` | - | Owner MUTATION | `mas.sc.context.create` | `SC.CREATE_SM_CONTEXT` | `sc.context-created` |
| 6 | `register_uecm` | `MAS_SC_REGISTER_UECM` | - | Owner MUTATION | `mas.sc.uecm.register` | `SC.REGISTER_UECM` | `sc.uecm-registered` |
| 7 | `create_policy` | `MAS_PA_CREATE_SM_POLICY` | - | Owner MUTATION | `mas.pa.sm.policy.create` | `PA.CREATE_SM_POLICY` | `pa.policy-association-created` |
| 8 | `decide_anchor` | `MAS_UPS_DECIDE_ANCHOR` | - | Owner MUTATION | `mas.ups.anchor.decide` | `UPS.DECIDE_ANCHOR` | `ups.anchor-selected` |
| 9 | `allocate_address` | `MAS_IAM_ALLOCATE_ADDRESS` | - | Owner MUTATION | `mas.iam.address.allocate` | `IAM.ALLOCATE_ADDRESS` | `iam.address-allocated` |
| 10 | `update_policy` | `MAS_PA_UPDATE_SM_POLICY` | - | Owner MUTATION | `mas.pa.sm.policy.update` | `PA.UPDATE_SM_POLICY` | `pa.policy-updated` |
| 11 | `create_charging` | `MAS_CA_CREATE_CHARGING` | - | Owner MUTATION | `mas.ca.charging.create` | `CA.CREATE_CHARGING` | `ca.charging-step-skipped` |
| 12 | `create_user_plane` | `MAS_UPN_CREATE_UP_SESSION` | - | Owner MUTATION | `mas.upn.up.session.create` | `UPN.CREATE_UP_SESSION` | `upn.n4-session-established` |
| 13 | `signal_access` | `MAS_SSM_SIGNAL_UE_AN` | - | Owner MUTATION | `mas.ssm.ue.an.signal` | `SSM.SIGNAL_UE_AN` | `ssm.access-network-ready` |
| 14 | `activate_forwarding` | `MAS_UPN_MODIFY_UP_SESSION` | - | Owner MUTATION | `mas.upn.up.session.modify` | `UPN.MODIFY_UP_SESSION` | `upn.n3-synchronized` |
| 15 | `emit_events` | `MAS_SE_EMIT_EVENTS` | - | Owner MUTATION | `mas.se.establishment-event.record` | `SE.EMIT_EVENTS` | `se.establishment-event-recorded` |
| 16 | `confirm_context` | `MAS_CONTEXT_READ` | `MAS_SM_CONTEXT_ESTABLISHED` | Provider READ | `openamsm.smf.mas.context.read` | `ca-client-tools.openamsm.smf.mas.context.read` | `mas.context-read` |

The Owner IDs and Callable IDs above are checked against the pinned Owner 1.6.0 CapabilityContracts file. The public event Capability is `mas.se.establishment-event.record` bound to `SE.EMIT_EVENTS`; the historical `mas.se.events.emit` identifier MUST NOT be substituted.

### 13.5 Exact per-call argument projections

Call ids are `1..15` in dispatch order. `R` denotes the pinned request vector. Values marked as derived are the exact output fields fixed in Section 13.6; no default guessing is allowed.

| Call | Node | Capability | Exact keyword arguments |
|---:|---|---|---|
| 1 | `decode_n1` | NAS Decode | `{}` (the Host supplies private `n1_sm` material; query Schema is empty) |
| 2 | `validate_subscription` | `SC.VALIDATE_SUBSCRIPTION` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `dnn=R.dnn`, `sNssai=R.sNssai` |
| 3 | `secondary_auth` | `SAA.SECONDARY_AUTH` | `ue_identity=R.supi`, `required=validate_subscription.validation.secondary_auth_required` (`"0"`) |
| 4 | `create_context` | `SC.CREATE_SM_CONTEXT` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `dnn=R.dnn`, `sNssai=R.sNssai`, `subSummary=validate_subscription.validation.sub_summary` (`"subscriber-summary-1"`) |
| 5 | `register_uecm` | `SC.REGISTER_UECM` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `sessionKeys=create_context.context.session_keys` (`"session-keys-1"`) |
| 6 | `create_policy` | `PA.CREATE_SM_POLICY` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `dnn=R.dnn`, `sNssai=R.sNssai`, `pduSessionType=R.pduSessionType` (`"IPV4"`), `sessionKeys=create_context.context.session_keys` (`"session-keys-1"`) |
| 7 | `decide_anchor` | `UPS.DECIDE_ANCHOR` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `dnn=R.dnn`, `sNssai=R.sNssai` |
| 8 | `allocate_address` | `IAM.ALLOCATE_ADDRESS` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `dnn=R.dnn`, `allocator="LOCAL_POOL"`, `upAnchorReady=decide_anchor.anchor.up_anchor` (`"1"`) |
| 9 | `update_policy` | `PA.UPDATE_SM_POLICY` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `dnn=R.dnn`, `sNssai=R.sNssai`, `pduSessionType=R.pduSessionType`, `sessionKeys=create_context.context.session_keys` (`"session-keys-1"`), `ueAddrAllocated=allocate_address.address.ue_addr` (`"1"`), `policyAssociationId=create_policy.policy.policy_assoc_id` (`"policy-1"`) |
| 10 | `create_charging` | `CA.CREATE_CHARGING` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `ratingGroupRefs="default"` |
| 11 | `create_user_plane` | `UPN.CREATE_UP_SESSION` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `upIntent=update_policy.policy.up_intent` (`"up-intent-2"`), `upAnchorReady=decide_anchor.anchor.up_anchor` (`"1"`), `ueAddrAllocated=allocate_address.address.ue_addr` (`"1"`), `dnn=R.dnn`, `sNssai=R.sNssai`, `pduSessionType=R.pduSessionType` |
| 12 | `signal_access` | `SSM.SIGNAL_UE_AN` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `sessionKeys=create_context.context.session_keys` (`"session-keys-1"`), `ueAddrAllocated=allocate_address.address.ue_addr` (`"1"`), `n4Seid=create_user_plane.user_plane.n4_seid` (`"n4-seid-1"`) |
| 13 | `activate_forwarding` | `UPN.MODIFY_UP_SESSION` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `anTunnelTeid=signal_access.signal.an_tunnel_teid` (`"teid-1"`), `anTunnelIp=signal_access.signal.an_tunnel_ip` (`"192.0.2.1"`), `n4Seid=create_user_plane.user_plane.n4_seid` (`"n4-seid-1"`) |
| 14 | `emit_events` | `SE.EMIT_EVENTS` | `ue_identity=R.supi`, `psi=R.pduSessionId`, `event="ESTABLISHED"`, `sessionKeys=create_context.context.session_keys` (`"session-keys-1"`) |
| 15 | `confirm_context` | MAS Context READ | `supi=R.supi`, `pduSessionId=R.pduSessionId`, `contextKind="sc"` |

All value types and required fields MUST satisfy the pinned input Schemas. For example, `SAA.SECONDARY_AUTH.required` is the literal string `"0"` per its `const`, and `CA.CREATE_CHARGING.ratingGroupRefs` is `"default"`.

The fixture's source uses the following assignments (the complete set; each is captured exactly once):

- `admit_request`: `verdict` (Predicate result, not a Capability capture);
- `decode_n1`: `decoded` (call 1);
- `validate_subscription`: `validation` (call 2);
- `secondary_auth`: `auth` (call 3);
- `create_context`: `context` (call 4);
- `register_uecm`: `uecm` (call 5);
- `create_policy`: `policy` (call 6);
- `decide_anchor`: `anchor` (call 7);
- `allocate_address`: `address` (call 8);
- `update_policy`: `policy` (call 9; this is a different Node-local name from `create_policy.policy`);
- `create_charging`: `charging` (call 10);
- `create_user_plane`: `user_plane` (call 11);
- `signal_access`: `signal` (call 12);
- `activate_forwarding`: `forwarding` (call 13);
- `emit_events`: `events` (call 14);
- `confirm_context`: `context` (call 15) and `verdict` (Goal Predicate result).

### 13.6 Exact Fake Host outputs

The Fake Host returns these exact values. Every value satisfies the pinned Owner output Schema and every downstream argument satisfies the pinned input Schema. Values are copied deeply; the fixture never mutates a returned object.

| Call | Capability | Exact output |
|---:|---|---|
| 1 | NAS Decode | `{"protocol":"NAS_5GSM","status":"SUCCESS","messageType":"PDU_SESSION_ESTABLISHMENT_REQUEST","messageTypeCode":193,"lifecycle":"CREATE","direction":"UE_TO_NETWORK","rawLength":16,"header":{"extendedProtocolDiscriminator":46,"pduSessionIdentity":10,"procedureTransactionIdentity":1},"projection":{"pduSessionType":1},"ies":[],"qualification":{"complete":true,"qualified":true,"rawPreserved":true,"structuralParse":true,"projectionValid":true,"reencodeEligible":true,"reencodeVerified":true,"extensionRisk":false,"consumedBits":128,"totalBits":128,"ieToDo":[]},"diagnostics":[]}` |
| 2 | `SC.VALIDATE_SUBSCRIPTION` | `{"validated":"1","sub_summary":"subscriber-summary-1","secondary_auth_required":"0"}` |
| 3 | `SAA.SECONDARY_AUTH` | `{"phase":"SKIPPED"}` |
| 4 | `SC.CREATE_SM_CONTEXT` | `{"lifecycle":"OPERATIONAL","session_keys":"session-keys-1","sm_context_ref":"sm-context-1"}` |
| 5 | `SC.REGISTER_UECM` | `{"uecm_registered":"1"}` |
| 6 | `PA.CREATE_SM_POLICY` | `{"up_intent":"up-intent-1","authorized_qos":"qos-1","policy_assoc_id":"policy-1"}` |
| 7 | `UPS.DECIDE_ANCHOR` | `{"up_anchor":"1"}` |
| 8 | `IAM.ALLOCATE_ADDRESS` | `{"ue_addr":"1"}` |
| 9 | `PA.UPDATE_SM_POLICY` | `{"up_intent":"up-intent-2","authorized_qos":"qos-2","policy_assoc_id":"policy-1"}` |
| 10 | `CA.CREATE_CHARGING` | `{"charging_ref":"1"}` |
| 11 | `UPN.CREATE_UP_SESSION` | `{"est_done":"1","n4_seid":"n4-seid-1"}` |
| 12 | `SSM.SIGNAL_UE_AN` | `{"an_tunnel":"1","an_tunnel_teid":"teid-1","an_tunnel_ip":"192.0.2.1","ran_teid":"ran-1"}` |
| 13 | `UPN.MODIFY_UP_SESSION` | `{"n3_synced":"1","n4_seid":"n4-seid-1"}` |
| 14 | `SE.EMIT_EVENTS` | `{"last_event":"1"}` |
| 15 | MAS Context READ | `{"masId":"SC","status":"AVAILABLE","key":{"supi":"imsi-001010000000001","psi":10},"context":{"lifecycle":"ESTABLISHED","sessionKeys":"session-keys-1"}}` |

Receipt and Evidence conventions for the happy path:

- For call `n` with a MUTATION, the Fake Host returns `MutationRecord(CommitState.COMMITTED, Receipt(ref=f"receipt-{n}", invocation_id="mas-create-node-run-1", call_id=n, owner_id="openamsm.smf.mas", capability_id=<capability id>))`.
- For every call, it returns `EvidenceRef(ref=f"evidence-{n}", guarantee=<Section 13.4 guarantee>)` and `dispatched=True`.
- `verify_evidence(invocation, capability, call_id, evidence)` returns exactly `True` iff `evidence.ref == f"evidence-{call_id}"` and the guarantee equals the producing Capability's guarantee; otherwise `False`.
- No real network, Owner/Provider process or 5GC behavior is involved.

### 13.7 Expected RunResult assertions

The happy path MUST assert all of:

- `outcome.status is RunStatus.SUCCEEDED`;
- exactly the 16 Node names and order in Section 13.4;
- exactly the 15 call ids `1..15`, Capability IDs and Callable IDs in dispatch order;
- exactly 15 `CallRecord`s; `dispatch_state is DISPATCHED` for all;
- 13 MUTATION call records with `call_status is OK`, `commit_state is COMMITTED`, `mutation` and `receipt` present, `commit_proof.source is CURRENT_DISPATCH`, and the Receipt matching call id/Owner/Capability;
- 2 READ call records with `commit_state is None`, no mutation, no receipt, no commit proof;
- 13 entries in `outcome.mutations`, each COMMITTED and each identical to the corresponding call's `mutation`;
- exactly 15 `VerifiedEvidence` records, one per Predicate Evidence binding or per READ result as applicable, each resolving to the matching call id and guarantee;
- the final Goal Predicate evaluated PASS in the last revision;
- `actions_used == 15`, `action_budget == 16`, `len(HostInvocationLog) == 15`, no Host-internal Reconcile read;
- the exact argument maps of Section 13.5, compared as canonical JSON (RFC 8785);
- the exact outputs of Section 13.6 and the exact downstream projections in Section 13.5;
- no `UseResult` with `NOT_DISPATCHED` and a mutation field, and no `OK + NOT_COMMITTED` combination;
- `skill_module_id` equals the recorded source+contract+registry identity.

### 13.8 N1 Decode consumption and Predicate verdicts

The Provider's family-level NAS 5GSM Decode READ receives raw N1 through the Host private material/artifact slot. The Skill does not pass raw N1 as an argument; the query Schema is intentionally empty and the private `n1_sm` material is Host-supplied.

The Decode Predicate consumes all of the following from the pinned Decode output before the first Owner mutation:

- `protocol == "NAS_5GSM"`;
- business `status == "SUCCESS"`;
- `messageType == "PDU_SESSION_ESTABLISHMENT_REQUEST"` and `messageTypeCode == 193` (`0xC1`);
- `lifecycle == "CREATE"`;
- `direction == "UE_TO_NETWORK"`;
- `rawLength > 0`;
- `header.extendedProtocolDiscriminator == 46` (`0x2E`);
- `header.pduSessionIdentity == Invocation.pduSessionId` (10);
- `qualification.complete`, `qualified`, `rawPreserved`, `structuralParse`, `projectionValid`, `reencodeEligible`, `reencodeVerified` are all `true`;
- `qualification.extensionRisk is false`;
- `qualification.consumedBits == qualification.totalBits`;
- `qualification.ieToDo == []`;
- `projection.pduSessionType == 1` (IPv4 canonical encoding).

Verdict mapping:

| Decode business situation | Decode `CallStatus` | Predicate verdict | Required routing |
|---|---|---|---|
| All fields valid and PSI/request correlated | `OK` | `PASS` | Proceed to first Owner MUTATION |
| Known wrong message type/code, lifecycle, direction, EPD, PSI, PDU Session Type, or `status INVALID`/`DUPLICATE_IE` | `OK` | `FAIL` | `failed` terminal; zero Owner mutations |
| `status PARTIAL`/`UNSUPPORTED_MESSAGE`/`UNSUPPORTED_IE`/`NOT_QUALIFIED`, unknown enum, incomplete qualification, extension risk, non-empty `ieToDo`, missing header/projection data | `OK` | `UNKNOWN` | `unresolved` terminal; zero Owner mutations |
| Host reports no dispatch (`dispatched=False`, `DENIED`) or a non-OK call status | `DENIED`/`FAILED`/`OUTCOME_UNKNOWN` | not evaluated | Call-status routing first; zero Owner mutations |
| READ business `UNAVAILABLE`-style result | `OK` | Predicate decides; never rewritten as call failure | No conflation of Runtime call status with business status |

Capturing the Decode output or recording its Evidence without evaluating these values is not acceptance. A test MUST mutate each listed Decode field and assert the PASS/FAIL/UNKNOWN route and the zero-Owner-mutation property.

### 13.9 Required negative and boundary scenarios

Each scenario drives the real pipeline and kernel with a variant Fake Host reply. Expected values are exact.

| # | Scenario | Injected Host behavior | Expected Run |
|---:|---|---|---|
| 1 | Decode wrong message type | call 1 returns `messageType="PDU_SESSION_RELEASE_REQUEST"`, `messageTypeCode=209` | Node `decode_n1` calls Predicate FAIL -> `failed`; `FAILED`; calls = 1; mutations = 0 |
| 2 | Decode partial qualification | call 1 `qualification.qualified=false`, `status="PARTIAL"` | Predicate UNKNOWN -> `unresolved`; `UNRESOLVED`; calls = 1; mutations = 0 |
| 3 | Decode PSI mismatch | call 1 `header.pduSessionIdentity=11` | Predicate FAIL -> `failed`; `FAILED`; calls = 1; mutations = 0 |
| 4 | First Owner mutation denied | call 2 returns `HostResult(DENIED, dispatched=False, reason="AUTHORIZATION_DENIED")` | `SAFE_STOPPED`; calls = 2; mutations = 0; no receipt/proof on the denied `UseResult`; actions_used = 1 (call 1 kept, call 2 refunded); no call 3 |
| 5 | Owner mutation verified NOT_COMMITTED | call 3 returns `FAILED` with `MutationRecord(NOT_COMMITTED, Receipt(...))` | `FAILED`; calls = 3; one NOT_COMMITTED mutation preserved; no retry; no call 4 |
| 6 | Owner mutation OUTCOME_UNKNOWN | call 3 returns `OUTCOME_UNKNOWN` with an un-reconciled Receipt | `UNRESOLVED`; calls = 3; one OUTCOME_UNKNOWN mutation; no call 4; no retry |
| 7 | Host reconciles to COMMITTED before reply | call 3 internally performs one Reconcile READ and returns `OK` with COMMITTED proof for the original operation | Run completes all 16 Nodes; 13 COMMITTED mutations; Host internal Reconcile reads = 1; `actions_used = 15`; Host authoritative ledger = 16 <= effective 16 |
| 8 | Deduplicated prior COMMITTED | call 3 returns `FAILED`, `reason="DUPLICATE_MUTATION"`, `prior_mutation=COMMITTED`, `dispatched=False`, no current mutation | `FAILED`; `UseResult.commit_state=COMMITTED`, `commit_proof.source=PRIOR_MUTATION`, no `mutation`, no output; no new mutation record; no call 4; action refunded |
| 9 | Reconcile remains UNKNOWN | call 3 returns `OUTCOME_UNKNOWN` after an internal Reconcile READ | `UNRESOLVED`; one internal Reconcile read recorded by Host; no later mutation; completed Run is not rewritten later |
| 10 | Final Goal predicate FAIL | call 15 context output says `lifecycle="RELEASED"`; Predicate FAIL | `FAILED`; 13 committed mutations retained; no `SUCCEEDED` |
| 11 | Final Goal predicate UNKNOWN | call 15 output lacks typed `context.lifecycle` or Evidence unavailable | `UNRESOLVED`; no `SUCCEEDED` |
| 12 | READ business `UNAVAILABLE` | call 15 returns `status="UNAVAILABLE"` with `CallStatus.OK` | Call status stays OK; the Goal Predicate returns FAIL for a verified non-established state; no call-status rewrite; Run `FAILED` |
| 13 | Goal PASS becomes stale | test-only source evaluates Goal PASS, performs one later MUTATION, then calls `succeed()` without re-evaluating | `FAILED:STALE_GOAL_CHECK`; later mutation present; no `SUCCEEDED` |
| 14 | Post-blocker dispatch attempt | test-only source ignores a blocker and calls `ctx.use` again | That call is `NOT_DISPATCHED`/`FAILED:RUN_BLOCKED`; Host invocation log unchanged; no mutation record appended |
| 15 | Replay same session | run the commanding fixture twice with the same Host session ledger | second Run creates zero additional external mutation submissions; Host dedupe path is exercised; no duplicate COMMITTED record |
| 16 | Missing/mismatched proof | call 3 returns `OK` with a receipt whose `call_id` is wrong, or no mutation proof after dispatch | `UNRESOLVED`; OUTCOME_UNKNOWN mutation recorded; no output; no retry |
| 17 | Invalid Host accounting | call 3 returns `DENIED` with `dispatched=True` or Evidence | `UNRESOLVED`; no clean safe stop; unknown record retained |
| 18 | Pre-dispatch invalid argument | source passes an unknown field or wrong type to an Owner MUTATION | Runtime rejects before Host dispatch; `FAILED:CAPABILITY_ARGUMENT_INVALID`; Host log shows no call |

The fixture MUST NOT claim real Owner/Provider integration from any row. All rows are Fake Host evidence.

### 13.10 Fixture lock and non-claims

The fixture implementation MUST use this layout under `tests/fixtures/mas_create/`:

~~~text
tests/fixtures/mas_create/
  procedure.py          the Skill source; module name "procedure"
  contract.py           declarations only; not imported or executed by Runtime
  predicates.py         trusted Predicate evaluators (bound package code)
  host_bindings.py      Provider Host Capability bindings (fixture-only)
  schemas/
    mas-create-request.schema.json
    mas-sc-context-projection.schema.json
    mas-create-request-admitted-bindings.schema.json
    nas-5gsm-create-request-qualified-bindings.schema.json
    mas-sm-context-established-bindings.schema.json
  fixture.lock.json
~~~

Before acceptance is claimed, a committed fixture lock must record:

- the exact Owner package identity and CapabilityContracts blob;
- the exact Provider commit and Schema blob identities;
- the SHA-256 of every fixture-local Schema, Predicate binding Schema, Predicate registry file and Provider Host binding file;
- the generated `.pyi` digests;
- the exact source SHA-256 of the fixture Skill.

The acceptance report must state: `Fake Host only; no real Owner, Provider, network, 5GC, YAML E2E or ca-agent-next integration evidence.` Passing this fixture proves the Python authoring/runtime contract against deterministic Host behavior, not CA business correctness or production readiness.

## 14. Test design and acceptance conditions

### 14.1 Test tiers and the no-mock rule

Runtime acceptance tests MUST exercise the real implementation:

- real `SchemaRegistry`/`SchemaResolver`;
- real `parse_skill`/`validate_skill`/`lower_skill`/`register_skill`;
- real `ExecutionKernel` and `PredicateEngine`;
- real `run_nodes` and `run_procedure`;
- a Fake `HostPort` only at the Host boundary, implementing the real protocol and returning deterministic `HostResult` values.

The tests MUST NOT:

- monkeypatch or replace the validator, lowerer, kernel, predicate engine, goal gate or mutation tracker;
- use a "runtime double" that returns the expected RunResult;
- assert only on logs produced by a parallel test-only state machine;
- skip `lower_skill` or `register_skill` and call Node functions directly;
- treat a pytest PASS as a real Owner/Provider or E2E result.

A Fake Host may record invocations and simulate authorization, dispatch, receipts, proofs, Evidence and Reconcile exactly as the real Host would; that is boundary simulation, not Runtime mocking.

### 14.2 Source pipeline and AST tests (`tests/test_source_pipeline.py`, `tests/test_ast_grammar.py`)

Positive cases:

1. The complete fixture source parses, validates, lowers, registers and runs.
2. Every allowed statement/expression category in Section 12.1 appears in at least one accepted test source, including arithmetic, comparisons, boolean operators, list/tuple/dict literals and literal-key subscripts.
3. A source at each structural limit boundary passes; one byte/node/depth/Node/capture over each limit fails with the exact diagnostic.
4. `load_skill_source` reads one explicit file, computes the exact digest and rejects a BOM, non-UTF-8 bytes, an oversized file and a digest mismatch.

Negative cases MUST include, each asserting a located `Diagnostic` code:

- module-level assignment, `print`, `if __name__`, class, nested function and class body;
- wildcard import, alias import, relative import, non-allowlisted module, function-local import, `importlib`, `__import__`, `eval`, `exec`, `compile`;
- `@node(entry=True)`, `@node()` with arguments, stacked decorators, alias decorator, decorated non-function;
- Node with zero parameters, extra parameters, defaults, `*args`, `**kwargs`, keyword-only or positional-only parameters;
- duplicate Node names, multiple entries, zero entries, unreachable Node, cycle, self-transfer, fallthrough, transfer to a string/expression/imported name, terminal call used as an expression;
- author `return`, `raise`, `assert`, `pass`, `break`, `continue`, `try`, `except`, `except*`, `finally`, `with`, `async with`, `async def`, `await`, `yield`, `yield from`, `match`, loops;
- lambda, comprehensions, f-strings, slices, star expressions, dynamic attribute access, arbitrary method/function calls, `getattr`, `setattr`, `vars`, `locals`, `globals`, `open`, subprocess/network calls;
- reassignment, augmented assignment, destructuring, chained assignment, walrus, `del`, `global`, `nonlocal`, aliasing, duplicate capture name;
- `C.UNKNOWN`, `P.UNKNOWN`, computed C/P attribute, local shadowing of `C`/`P`, capability identity mismatch, unknown Predicate, phase mismatch;
- unknown output field, open-object field without refinement, non-dominating binding, branch-join ambiguous binding, output read without OK refinement;
- a raw imported `ModuleType` passed to `run_nodes` -> `RAW_MODULE_REJECTED`/`REGISTERED_SKILL_REQUIRED`.

Every negative case asserts that no Host invocation occurred and no Node record was created.

### 14.3 Node discovery and graph tests (`tests/test_node_discovery.py`)

1. Unique entry is inferred from zero in-degree, independent of textual order.
2. A Node with two incoming edges is not selected as entry.
3. Multiple/zero entries, unreachable Node and cycle fail with the exact codes.
4. Node names/order are preserved in source order in `ValidatedSkillModule` and in the `RegisteredSkill` Node table.
5. Duplicate names and invalid signatures fail before lowering.
6. Every `ctx.next` target appears in the Node table; a target mutation attempt is statically impossible.
7. Terminal Nodes have no outgoing edge; a terminal Node that calls `ctx.next` is rejected or fails closed.
8. `run_nodes` with a contract that disagrees on event type, request Schema, capability set, installed capability identity, goal set or budget fails before Node 1.

### 14.4 Immediate transfer, branch and terminal tests (`tests/test_control_transfer.py`, `tests/test_branching.py`)

1. A lowered Node with a sentinel after `ctx.next()` does not execute the sentinel.
2. A lowered Node with a sentinel after each terminal call does not execute it.
3. A `try/finally`, `except BaseException`, suppressing `with` manager, helper call and author `return` are rejected at validation; the test asserts the located grammar diagnostic and zero execution.
4. A three-branch `if / elif / else` with three different transfer targets executes exactly the selected target and no other.
5. A branch condition on `Verdict`/`CallStatus` routes to the expected Node for every enum value; `else` handles the remaining case.
6. A branch that falls through to a terminal is accepted; a branch with a fallthrough path is rejected.
7. `ctx.next()` returns immediately even when the transfer is inside the last branch of a nested `if`.
8. Terminal calls produce the expected `RunStatus` and omit no prior mutation records.
9. `ctx.stop()` without a blocker yields `FAILED:STOP_WITHOUT_BLOCKER`; with a blocker it returns the blocker status.
10. A Node exception yields `FAILED:NODE_EXCEPTION` and preserves earlier records.
11. A normal return from a Node is rejected statically; a synthetic lowered Node that returns normally (test-only artifact, not accepted source) is failed closed at runtime with `NODE_RETURNED_WITHOUT_TRANSFER`.

### 14.5 Cross-Node binding and dominance tests (`tests/test_cross_node_binding.py`, `tests/test_dataflow_dominance.py`)

1. A value captured in Node A is read exactly in Node B via `A.name.field`; the runtime value equals the captured output and is independent of mutable globals.
2. The same capture is read by two later Nodes; both see the same immutable value.
3. Reading a Node that has not executed is impossible in accepted source; a test-only runtime accessor attempt fails with a binding error.
4. The producer-Node-dominates-but-assignment-does-not example in Section 6.4 is rejected with `BINDING_NOT_DOMINATING`.
5. An assignment after the transfer is dead code and rejected/unreachable.
6. An assignment on one branch and not the other is rejected at the join.
7. The same name assigned on both branches is `BINDING_AMBIGUOUS`.
8. An assignment before the branch dominates both branches and is accepted.
9. Reassignment in the same Node is rejected.
10. Cross-Node references survive only within the Run; after `finish()`, a test-only accessor cannot read a prior Run's binding.
11. Defensive-copy test: mutating an exposed list mapping view is rejected/read-only and cannot change the stored output.
12. Status refinement: reading a business field in a non-OK branch or after a join without an OK proof is rejected with `BINDING_STATUS_UNAVAILABLE`; reading `call_status`/`commit_state` is allowed on all paths.
13. Field validation: a field absent from the output Schema, a field of the wrong refined type, and a field hidden behind an open object without a refinement Schema are each rejected.

### 14.6 Schema tests (`tests/test_schema_registry.py`, `tests/test_pyi_generation.py`)

1. Exact `(schema_id, version)` resolution succeeds; a different version, unknown ID and `latest`-style reference fail.
2. Duplicate `(schema_id, version)` with different digests is a conflict; identical digest is idempotent.
3. A `FIXTURE` schema claiming a canonical URI is rejected; a canonical schema replaced by a fixture definition is rejected.
4. A refinement that relaxes `additionalProperties`, removes a required field, widens a type or contradicts a `const`/`enum` is rejected; a valid narrowing refinement is accepted.
5. Request validation rejects missing/extra/wrongly typed fields, an invalid SUPI pattern, PSI outside 1..15 and a non-IPv4 `pduSessionType`.
6. Capability input/output refs resolve to the exact pinned `$id`/version/digest; a wrong output SchemaRef fails binding.
7. `C.NAME` resolves to the exact canonical object; a same-ID different object passes ID checks but fails identity checks against `contract.capabilities`/`installed_capabilities`.
8. `P.NAME` resolves to the exact `PredicateRef`; an unknown alias, duplicate alias, wrong phase and stale registry digest each fail.
9. The generated `.pyi` is byte-for-byte deterministic across two runs and across processes; the field types match the resolved Schemas; no invented field appears; a drift check fails when a Schema digest changes.
10. `.pyi` generation does not import or execute the Skill; a source with side-effect attempts still cannot produce a stub without failing validation.

### 14.7 `ctx.use()` state-machine tests (`tests/test_use_result_states.py`)

For every row of Section 8.6, a test drives a Fake Host reply and asserts the full tuple: `call_id`, `dispatch_state`, `call_status`, `commit_state`, `mutation`, `receipt`, `commit_proof`, output availability, Evidence tuple, blocker status/reason, action accounting and `RunResult.calls` membership.

Additional assertions:

1. A pre-dispatch refusal allocates a call id but never calls the Host and consumes no action.
2. A `DENIED` result has no mutation/receipt/proof/commit state and is never `NOT_COMMITTED`.
3. A known pre-dispatch `FAILED` with `dispatched=False` has no mutation and refunds the action.
4. A malformed HostResult, raised Host exception, missing proof and invalid dispatch accounting each fail closed as specified.
5. READ results always have `commit_state=None`, no mutation, no receipt and no proof.
6. MUTATION `OK + NOT_COMMITTED` is impossible; the kernel converts it to `FAILED:MUTATION_NOT_COMMITTED`.
7. Business output is unavailable for every non-OK result and for every non-COMMITTED mutation.
8. `call_id` is monotonic across refusals, failures and successes.
9. `arguments_digest` matches RFC 8785 canonicalization of the dispatched arguments and changes when an argument changes.
10. A call that violates the output Schema blocks `UNRESOLVED:HOST_OUTPUT_INVALID` and, for a mutation, retains the verified mutation record.

### 14.8 Receipt, Commit Proof and Evidence tests (`tests/test_evidence_receipts.py`)

1. A current-dispatch receipt with matching invocation/call/Owner/Capability yields a `CommitProof(CURRENT_DISPATCH)` and a typed `COMMITTED` state.
2. A current but mismatched receipt (wrong call id, invocation, Owner or Capability) yields `UNRESOLVED`, an OUTCOME_UNKNOWN mutation record if dispatch may have occurred, and no `NOT_COMMITTED`.
3. A prior-dispatch receipt for dedupe yields `CommitProof(PRIOR_MUTATION)` and no current `mutation`.
4. `verify_evidence` returning `True` yields `VerifiedEvidence` with exact call id/capability/guarantee; `False`, `None`, an exception and a wrong ref each yield `EVIDENCE_UNAVAILABLE`.
5. A Predicate Evidence slot bound to a `UseResult` from the wrong Capability, wrong guarantee, non-OK status or a different Run fails before the evaluator.
6. A verified Evidence set followed by an evaluator exception yields UNKNOWN with `CHECK_EXCEPTION` and retains the verified Evidence in the check record.
7. A checked `UseResult` is traceable through `RunResult.calls`, `ExecutionOutcome.mutations` and the Predicate check record to the same call id.
8. No test observes a Receipt, Commit Proof or MutationRecord for a never-dispatched call.

### 14.9 UNKNOWN, Reconcile and duplicate-dispatch tests (`tests/test_unknown_reconcile.py`)

1. `OUTCOME_UNKNOWN` on a mutation sets `UNRESOLVED`, preserves the receipt/unknown record, and prevents every later Capability call (`RUN_BLOCKED`, no Host invocation).
2. `OUTCOME_UNKNOWN` on a READ sets `UNRESOLVED` and prevents later mutations.
3. Host Reconcile to COMMITTED before reply lets the Run continue; zero additional mutation submissions occur for the reconciled operation.
4. Host Reconcile to NOT_COMMITTED yields `FAILED`, preserves the receipt, and does not retry; a second `ctx.use` is blocked or absent from the accepted graph.
5. Host Reconcile remains UNKNOWN -> `UNRESOLVED`; a later Host-side reconciliation does not rewrite the completed RunResult.
6. `ctx.unknown(reason)` does not call Reconcile, does not dispatch, and retains prior mutations.
7. Dedupe `DUPLICATE_MUTATION` -> `FAILED`, proof of prior COMMITTED, no current mutation, no second submission.
8. Dedupe `RETRY_REQUIRED` -> `FAILED`, proof of prior NOT_COMMITTED, no automatic retry.
9. Dedupe `MUTATION_PENDING`/`MUTATION_OUTCOME_UNKNOWN` -> `UNRESOLVED`, no automatic retry.
10. A post-blocker `ctx.use` does not reach the Host and appends no mutation record.
11. Replaying the same Fake Host session produces zero additional mutation submissions.

### 14.10 Goal and terminal tests (`tests/test_goal_gate.py`)

1. Goal PASS in the final revision + no blocker -> `SUCCEEDED`.
2. No Goal evaluation -> `FAILED:INCOMPLETE_GOAL_CHECKS`.
3. Goal PASS followed by a mutation -> `FAILED:STALE_GOAL_CHECK` when `succeed()` is called without re-evaluation.
4. Goal PASS followed by a successful READ -> `FAILED:STALE_GOAL_CHECK`.
5. Goal FAIL -> `FAILED`; Goal UNKNOWN -> `UNRESOLVED`.
6. A PASS for a non-Goal POSTCONDITION does not satisfy the Goal gate.
7. A Goal PASS with a blocker present cannot produce `SUCCEEDED`.
8. `ctx.succeed()` after Goal re-evaluation in the final epoch yields `SUCCEEDED`.
9. A RAF/unknown mutation present at `succeed()` time cannot yield `SUCCEEDED`.
10. Every terminal path preserves `outcome.mutations`, `RunResult.calls` and check records.

### 14.11 Kernel conformance tests (`tests/test_kernel_conformance.py`)

1. A parameterized transition suite executes every row of Sections 8.6 and 9.6 directly against the kernel and asserts the exact state tuple.
2. An equivalent READ/MUTATION/failure scenario driven through `run_procedure` and `run_nodes` yields the same call-status/dispatch-state/commit-state/mutation/action/blocker/terminal sequence.
3. The legacy test suite passes unchanged (except the documented call-id defect assertion, if any).
4. A static scan/CI check asserts that the Node adapter does not define duplicate governed methods (`_block`, `_advance`, `_goal_failure_reason`, `_record_mutation`, `_valid_prior_mutation`, `_verify_ref`, `_finish`).
5. The action-budget tests in Section 10.4 pass for both adapters.
6. The call-id test proves monotonic ids in both adapters.

### 14.12 Full MAS Create Fake Host test (`tests/test_mas_create_fake_host.py`, `tests/test_mas_create_negative_paths.py`)

1. Happy path: all Section 13.7 assertions.
2. N1 Decode consumption: each Decode field in Section 13.8, with PASS/FAIL/UNKNOWN routing and zero Owner mutations on non-PASS.
3. All Section 13.9 negative scenarios with exact call counts, mutation counts, action counts, dispatch states, receipts/proofs and terminal statuses.
4. Exact per-call argument projections and outputs from Sections 13.5 and 13.6, compared as canonical JSON.
5. Cross-Node binding values: `sessionKeys`, `subSummary`, `upAnchorReady`, `ueAddrAllocated`, `policyAssociationId`, `upIntent`, `n4Seid`, `anTunnelTeid`, `anTunnelIp` equal the exact fixture values.
6. Evidence/receipt counts: 13 COMMITTED mutations, 15 verified Evidence records, 15 calls.
7. Budget: `actions_used == 15`, `action_budget == 16`, Host budget 20, no Reconcile read on the happy path; Reconcile variant consumes the Host ledger as specified.
8. Final Goal PASS and `SUCCEEDED`; negative variants never produce `SUCCEEDED`.
9. The fixture test asserts its source SHA-256, contract id, Schema digests and `.pyi` digests against the fixture lock; a changed pin fails the test.
10. A test asserts the fixture does not perform real network I/O, real Owner/Provider calls or YAML compiler execution.

### 14.13 CI, determinism and evidence honesty

- CI runs `ruff check`, `ruff format --check` and the full pytest suite on Ubuntu and Windows for the exact head.
- Fixture tests must be deterministic: no ambient clock, randomness, filesystem discovery, network or test-order dependence.
- A test report must state which tier each test exercises: unit, Fake Host integration, or real integration. No test may claim real Owner/Provider/5GC evidence.
- A passing pytest suite is not an APPROVE, not a design freeze, and not a production-readiness claim.

## 15. Implementation sequence after acceptance

Implementation does not begin until this design is independently accepted and the maintainer authorizes the implementation phase. The sequence is chosen so governance semantics are shared before any new author API appears:

1. **Shared kernel extraction (no new author API).** Extract `ExecutionKernel` and `PredicateEngine` from `ExecutionContext`; keep `run_procedure` behavior; add kernel unit tests, legacy regression tests, call-id correction and the conformance harness. No Node adapter yet.
2. **Source pipeline.** `SkillSource`, `load_skill_source`, parse limits, diagnostics, construction-guarded artifacts.
3. **Validator: grammar, Node graph and signatures.** Closed AST allowlist, decorator collection, entry inference, acyclicity/reachability, fallthrough, exact diagnostics.
4. **Lowering, registration and entry guard.** Private return tokens, constant binding, compiled execution namespace, `RegisteredSkill`, rejection of raw modules, `run_nodes` binding checks.
5. **Schema registry/resolver and `.pyi`.** Exact ref resolution, refinement validation, request/input/output checks, deterministic stubs.
6. **Capture, cross-Node namespace, dominance and status refinement.** Statement CFG, inter-Node CFG, dominator analysis, binding facts, field typing.
7. **Predicate engine and Node contract.** `PredicateContract`/registry, Evidence slot binding, exception mapping, Goal pass recording through the shared kernel.
8. **Fake Host and fixture artifacts.** Commit the fixture-local request/refinement/Predicate/binding files, generate the lock, implement the Fake Host, run the happy path.
9. **Negative, UNKNOWN, Reconcile, dedupe, budget and Goal tests.** Every row of Sections 8.6, 9.6, 13.8 and 13.9.
10. **Independent implementation review, then independent integration review.** Check preservation of Host, Receipt, Evidence, action-budget, replay, Reconcile and Goal semantics; exact-head CI on both platforms.

Each increment is a separate reviewable change. Do not combine the kernel extraction, parser/lowerer and Fake Host into one large PR.

## 16. Non-goals

- No YAML compatibility layer, migration or YAML E2E integration.
- No modification to ca-skills #105, ca-agent-next, the Compiler `/2` contract, CA-SL 1.6.0 or Owner MAS 1.6.0.
- No MAS-specific business logic in Runtime core.
- No Decision Model, Capability Plan or Procedure generator.
- No `@procedure`/`@check` authoring surface in Node mode; no dual syntax.
- No author-supplied `bind=` alias, `entry=True`, `goto()`, dynamic Node registration or imported-module entry.
- No second execution state machine for Node mode.
- No automatic retry of unknown or proven NOT_COMMITTED mutations; no rollback fiction.
- No fabricated MutationRecord, Receipt, Commit Proof or `NOT_COMMITTED` for a never-dispatched call.
- No hand-written Evidence map, locally declared Schema, second Capability registry or duplicate Predicate registry.
- No claim that AST validation is a sandbox.
- No claim of CPU/memory-bounded execution or denial-of-service resistance.
- No real Owner/Provider/5GC/YAML E2E or production-readiness claim from the Fake Host fixture.
- No merge, Ready transition, release, Tag or design freeze by this document.
- No dependency on the closed ca-schemas PR #2 or any unreleased Schema package.

## 17. Requirement traceability

### 17.1 P1 and P2 closure (integration review at `047248c`)

| Finding | Resolution in this revision | Primary sections | Acceptance tests |
|---|---|---|---|
| P1-01 pre-import AST boundary | Source pipeline, `SkillSource`, `ValidatedSkillModule`, `RegisteredSkill`, AST decorator collection, lowered execution image, raw-module rejection, no module side effects | 4, 3.5 | 14.2, 14.3 |
| P1-02 Schema registry/aliases | `SchemaRef`, `SchemaRegistry`, `SchemaResolver`, Capability input/output bindings, request Schema, Predicate bindings, refinement rules, `C`/`P` resolution, `.pyi` | 7, 3.3-3.5, 6.7 | 14.6 |
| P1-03 per-call result and evidence | `UseResult`, call id, `DispatchState`, `CommitState`, `MutationRecord`, Receipt, `CommitProof`, Evidence verification, full state table, no-fabrication rules, traceability invariants | 8 | 14.7, 14.8 |
| P1-04 shared kernel | Single `ExecutionKernel`/`PredicateEngine`, ownership matrix, transition table, adapters, conformance obligations | 9 | 14.11 |
| P2-01 action budget | Positive-int validation, exact `min(Host, Skill)` rule, refund/Reconcile accounting | 10.4 | 14.11 |
| P2-02 Predicate exception mapping | Preserved `CHECK_EXCEPTION -> UNKNOWN`, invalid result -> FAILED, evidence-unavailable distinction | 11 | 14.8, 14.9 |
| P2-03 structural vs execution bounds | Exact structural limits; explicit non-claim for CPU/memory; separate isolation required | 12.3, 12.4 | 14.2 |
| P2-04 reproducible MAS fixture | Pinned request vector, exact per-call arguments, exact schema-valid outputs, expected states, negative variants, fixture lock | 13 | 14.12 |
| P2-05 PR #15 disposition | Explicit non-normative/non-mergeable target; owner disposition decision after acceptance; no reuse of its API | 2.1 | Review-level, not runtime test |

### 17.2 The twelve required design questions

| # | Question | Answer location | Executable acceptance |
|---:|---|---|---|
| 1 | Complete lifecycle from source to Run | 1.1, 4.1-4.7 | 14.2, 14.3 |
| 2 | How `@node` is assembled automatically | 4.5, 5.1 | 14.2, 14.3 |
| 3 | How the entry Node is discovered | 5.1, 5.2 | 14.3 |
| 4 | How `ctx.use()` checks arguments and Schema | 7.4, 7.7, 8.9 | 14.6, 14.7 |
| 5 | How `ctx.next()` immediately exits the current Node | 5.3, 5.4, 5.5 | 14.4 |
| 6 | How cross-Node references work | 6.1-6.3 | 14.5 |
| 7 | How branch dominance analysis works | 6.3-6.5 | 14.5 |
| 8 | How UNKNOWN prevents later mutations | 8.6, 9.6, 10.2 | 14.9 |
| 9 | How Host performs Reconcile | 9.8, 10.2 | 14.9 |
| 10 | How Receipt, Commit Proof and Evidence are verified | 8.4, 8.5, 8.10 | 14.8 |
| 11 | How Goal PASS is determined | 10.3 | 14.10 |
| 12 | How the full MAS Create Fake Host is independently verified | 13, 14.12 | 14.12 |

### 17.3 API and data-structure index

| Artifact | Defined in |
|---|---|
| `SkillSource`, `ParsedSkillModule`, `ValidatedSkillModule`, `LoweredSkillModule`, `RegisteredSkill`, `NodeHandle` | 4.1, 4.3, 4.4 |
| `NodeSkillContract`, `CapabilityBinding`, `PredicateBinding`, `PredicateRef`, `PredicateContract`, `PredicateEvidenceSlot`, `PredicateRegistry` | 3.3, 3.4, 7.4 |
| `SchemaRef`, `SchemaDefinition`, `SchemaRegistry`, `SchemaResolver` | 7.1-7.3 |
| `UseResult`, `CallRecord`, `DispatchState`, `CapabilityEffect`, `CommitProof`, `VerifiedEvidence` | 8.2-8.5 |
| `ExecutionKernel`, `Blocker`, `PredicateEvaluation`, `RunResult` additive fields | 9.2-9.3 |
| `Diagnostic`, grammar and limits | 4.9, 12.1-12.3 |
| MAS request/outputs/arguments/verdicts | 13.3-13.9 |
| Test files and cases | 14 |

### 17.4 Invariant checklist for the implementer

Before opening an implementation PR, the implementer MUST be able to point to a test for each of these:

1. A raw module, path or unvalidated artifact cannot reach Node execution.
2. A module-level side effect is rejected before execution.
3. A transfer cannot be intercepted by authored exception/context-manager/helper syntax.
4. Binding-level dominance is enforced, not Node-level reachability.
5. Business output reads require an OK refinement.
6. `C`/`P` aliases bind to exact canonical objects.
7. Schema identity is exact and versioned; a fixture cannot replace a canonical Schema.
8. Every `UseResult` has a call id and `RunResult.calls` entry.
9. Never-dispatched calls have no mutation/receipt/proof/commit state.
10. `NOT_COMMITTED` requires a verified receipt and proof.
11. `OUTCOME_UNKNOWN` blocks every later dispatch.
12. Receipt and Evidence verification use the exact call id.
13. The Node adapter and legacy adapter share one kernel.
14. Goal PASS is epoch-sensitive; stale passes cannot succeed.
15. The effective action budget is `min(Host, Skill)`.
16. The MAS fixture request, arguments, outputs and states are reproducible.
17. The Fake Host fixture is not described as real E2E evidence.

## 18. Open items and explicit non-claims

This revision closes the design-level P1/P2 findings, but the following remain open and are NOT claimed complete:

1. **No implementation exists.** The kernel extraction, source pipeline, validator, lowerer, Node runner, Schema resolver, Predicate engine, `.pyi` generator and Fake Host are design targets. PR #16 remains documentation-only.
2. **No Fake Host acceptance pass is claimed.** The fixture-local request Schema, projection Schema, three Predicate binding Schemas, Predicate registry, Provider Host binding file and fixture lock are not created by this revision. Section 13 fixes their IDs and behavior; implementation must materialize and hash-lock them before acceptance.
3. **No independent review of this revision yet.** Prior reviews are COMMENT reviews. This revision requires a new exact-head independent review and the maintainer's decision; this document does not APPROVE or freeze itself.
4. **Sequencing gate remains open.** ca-agent-next #197 is not complete. This design-only closure was performed under explicit maintainer instruction; implementation and E2E work remain gated.
5. **PR #15 disposition is an owner decision.** This revision records the rule (non-normative, not a merge target, not reusable for v0.1) but does not close or modify PR #15.
6. **No security isolation and no CPU/memory bound.** v0.1 executes trusted source only. AST restrictions do not replace an OS/process sandbox. A future untrusted-code or bounded-execution requirement needs a separate design.
7. **No real integration evidence.** The MAS Create fixture is a deterministic Fake Host authoring/runtime acceptance case, not real Owner/Provider/5GC or YAML E2E evidence.
8. **No merge/Ready/release/Tag.** PR #16 stays OPEN / Draft, ADR 0004 stays Proposed, and no design freeze is declared.

The companion self-review record for independent-implementation feasibility is committed at `docs/reviews/2026-12-09-python-native-v0.1-design-closure-self-review.md`. It is a self-assessment by the design author, not an independent review.

