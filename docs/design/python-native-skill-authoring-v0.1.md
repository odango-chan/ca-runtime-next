# Python-native Runtime v0.1 - Independent Design Proposal

**Status:** Third-revision Draft design candidate. API freeze, ADR acceptance and implementation remain pending independent review.
**Repository:** odango-chan/ca-runtime-next
**Tracking:** Issue #13 / PR #16
**Revision base for this pass:** `ae34ab32db42650977f77fa2b0b60bada29b26aa` (PR #16 head reviewed by `6257809651` and `6257833237`); corrected after the two independent reviews of head `2793c18c381ee4c7c0b2a81bae682ba08c6f3c50` (`6258835189` and `6258835535`) and the two independent reviews of head `bf58a2f39790815baf6b111001d4f4d1b669e4e6` (`6259264803` and `6259265222`)
**Target base:** `main @ c006e773e8105eb608685bee65b8e94b13cc0992`
**Scope:** A new, independent Python-native Runtime. The existing YAML Runtime (`run_procedure`, `SkillContract`, `Check`, `CallResult`) is unchanged and is not a dependency, compatibility target or migration source.

## 0. How to read this revision

This third revision closes the four P1 findings and the P2 clarifications of the two independent reviews at `ae34ab3`, and applies one architectural correction that supersedes several earlier requirements:

> **Python-native Runtime v0.1 is an independent new Runtime. It does not preserve backward compatibility with the existing YAML Runtime.**

Consequences, all normative for this revision:

- `LegacyCheckAdapter`, legacy `CallResult`, `run_procedure`, `SkillContract`, `Check`, Observation positional mode, Evidence-Map keyword mode and the shared "legacy + Node" execution kernel are **withdrawn from the design**. No adapter, dual authoring syntax, migration path, compatibility test or future-compatibility hook is specified.
- The new Runtime never reads a YAML Skill, a YAML artifact, a Compiler `/2` artifact or any earlier `procedure.py` contract.
- The existing YAML Runtime on `main` is not modified: no extraction, no refactor, no signature change, no behavior change and no test change.
- The new Runtime has its own model types, its own execution kernel, its own Predicate engine and its own `HostPort` protocol in a new package (`ca_runtime_native`, Section 9.1). It imports nothing from `ca_runtime`.
- The only shared vocabulary is Host-facing domain vocabulary: status enum names and values plus Receipt/Evidence semantics. Shared vocabulary is not a code dependency and not a compatibility layer.

The revision remains design-only. It does not implement the Runtime, does not claim a Fake Host acceptance pass, does not modify PR #15 or `main`, and does not accept ADR 0004.

The document is organized so that an implementer who did not participate in any prior review can build v0.1 from this document alone:

- Sections 1-3 fix the public authoring and binding surface, including `PredicateBinding`/`SkillBindings` and the interpreter/grammar identity.
- Section 4 fixes `Source -> Parse -> Validate -> Lower -> Register -> Execute`, the exact `LoweredSkillModule` artifact (including the capture and Predicate-site tables), the code-object extraction, the two image verifiers, `types.FunctionType` construction, canonical binding injection timing, and AST tamper detection (P1-01, P1-07, P1-08).
- Sections 5-6 fix Node discovery, transfer, binding capture, dataflow dominance and `.pyi` generation.
- Section 7 fixes the Schema registry, `SchemaLocation`, the pinned JSON Schema 2020-12 validator, the interpreter pin, and the refinement relation including schema-valued `additionalProperties` (P1-02, P2-01, P2-02, P2-05, P2-10).
- Section 8 fixes per-call identity, the current-versus-prior mutation state split, the unique immutable output snapshot, commit proof and Evidence binding (P1-03, P1-05, P1-10).
- Section 9 fixes the one and only Python-native execution kernel, its complete interface, the ownership matrix and the transition table. There is no second kernel, no adapter and no legacy mapping (P1-04 rewritten, P1-09).
- Sections 10-11 fix outcome, UNKNOWN, Goal, action budget and Predicate result/exception mapping.
- Section 12 fixes the closed AST grammar and separates structural bounds from execution bounds.
- Section 13 pins the MAS Create Fake Host fixture request, per-call arguments, outputs, states, Evidence accounting, the NAS PDU Session Type mapping and Host-private artifact lookup.
- Section 14 fixes the test design and acceptance conditions.
- Sections 15-18 fix implementation sequencing and phase gates, non-goals, requirement traceability including the reorganized Finding Closure Matrix, and open items.

Conventions in this document:

- `MUST`, `MUST NOT`, `SHOULD` and `MAY` are requirements on the implementation.
- "Run" means one bound Invocation execution. "Skill" means the source module plus its bound contract.
- "Host" means the implementer of the native `HostPort` protocol; it remains authoritative for authorization, dispatch, Owner proof, Receipt creation and Reconcile.
- "Fixture" means deterministic test material committed to this repository, never a real Owner, Provider, 5GC or YAML E2E artifact.
- "Current" means state produced by this call; "prior" means a verified mutation that the Host resolves from an earlier attempt or Run. Section 8 keeps the two namespaces separate.
- The words "frozen" and "accepted" are not used for this design itself: this PR remains OPEN / Draft and the design is not frozen by its author.

## 1. Decision summary

v0.1 keeps Python as the authoring syntax but does not execute ordinary imported Python modules. A Skill is a small statically analyzable Python subset that is loaded from source, parsed, validated, lowered, registered and only then executed. The new Runtime owns the validated/lowered artifact; Host owns Invocation validation, authorization, external dispatch, Owner proof and Reconcile.

The candidate authoring surface is unchanged from the previous revision, with the closure decisions added:

- Top-level `@node` functions. The unique entry is inferred from the validated control-flow graph; `@node(entry=True)` is not part of v0.1.
- `ctx.input` is a read-only, Schema-typed view of the Host-validated request.
- `ctx.use(C.CAPABILITY, keyword=value, ...)` is the only Capability invocation API for READ and MUTATION. The result is captured from its simple assignment name by the AST pass; authors do not provide `bind=`.
- `ctx.precondition(P.PREDICATE, ...)` and `ctx.postcondition(P.PREDICATE, ...)` use canonical Predicate references from an immutable registry. Every evaluator takes exactly one immutable `Mapping[str, object]` and returns exactly one `Verdict`.
- Ordinary Python `if / elif / else` expresses branches.
- `ctx.next(node_name)` is an immediate, terminal control transfer for the current Node, lowered to a private return token.
- `ctx.succeed()`, `ctx.fail(reason)`, `ctx.unknown(reason)` and `ctx.stop()` terminate the Run.
- Cross-Node results use a read-only reference such as `create_context.context.session_keys`.
- `C.NAME` and `P.NAME` resolve to canonical bound objects, not to locally declared Schemas or Predicates.
- `run_nodes()` accepts a `RegisteredSkill` produced by the validated pipeline; it does not accept an imported Python module.
- Capability calls, mutation tracking, receipt/proof verification, Evidence verification, the goal revision, the action budget, UNKNOWN, Reconcile and terminal/Goal outcomes all live in the Runtime's own single `ExecutionKernel`.
- Every `CallRecord` owns exactly one immutable, Schema-validated `output_snapshot`. `UseResult`, cross-Node capture and Predicate Evidence binding read that one value; there is no second output store and no `CallResult` translation.

The v0.1 authoring API does not expose `@procedure`, `@check`, explicit `bind=`, a separate Graph DSL, `goto()`, author-written `return`, a handwritten Evidence map, module-level executable statements, or dynamic Node registration. It also exposes no YAML/legacy entry point and no compatibility switch.

### 1.1 The lifecycle fixed by this revision

~~~text
SkillSource (bytes + sha256)
  -> parse_skill            -> ParsedSkillModule
  -> validate_skill         -> ValidatedSkillModule   (no Python module was imported or executed)
  -> lower_skill            -> LoweredSkillModule     (validated AST rewritten + compiled; capture/site tables fixed)
  -> register_skill         -> RegisteredSkill        (code objects bound to canonical objects; Node callables created)
  -> run_nodes              -> RunResult
~~~

The only step that executes any part of the Skill source is `register_skill` creating function objects from already compiled code, and `run_nodes` calling those functions. No step imports `procedure.py` with `importlib`, applies a decorator through Python's import machinery, runs module-level code, evaluates annotations, writes bytecode caches, or executes a module body. `lower_skill` invokes `compile()` on a validated, decorator-free, statement-restricted AST image; `compile()` parses/compiles but does not execute that image.

### 1.2 Invariants that must not be weakened

1. No Capability dispatch occurs before the source has passed `validate_skill` and `register_skill`.
2. No `run_nodes()` call can be made with a raw Python `ModuleType`, a plain function, a path, or a partially validated artifact.
3. A `UseResult` always belongs to exactly one call id in its Run; Receipt, Commit Proof and verified evidence always resolve back to that call id, or to an explicitly identified prior call in `prior_*` fields. Current-attempt fields and prior-mutation fields are never mixed.
4. A mutation that might have been dispatched never silently disappears. It either has a verified commit proof or is recorded as `OUTCOME_UNKNOWN`.
5. A call with `dispatch_state is NOT_DISPATCHED` has no current `MutationRecord`, Receipt, Commit Proof, `commit_state` or business output. It MAY carry verified `prior_*` values for a Host deduplication/reconcile resolution; those values never masquerade as the current call's mutation.
6. After any blocker, no further Capability dispatch occurs in that Run; only terminal Nodes may execute.
7. A Goal PASS is valid only in the latest goal revision and only through the kernel goal gate.
8. The Python-native Runtime has exactly one execution kernel (`ExecutionKernel`) and one Predicate engine. There is no second author mode, adapter, compatibility entry point or parallel state machine.
9. AST validation and source/AST limits are authoring controls, not a security sandbox and not a CPU/memory execution bound.
10. Host remains authoritative for authorization, dispatch accounting including internal Reconcile reads, Owner proof, Receipt creation and Reconcile.
11. Registration is process-local and interpreter-bound. No compiled or registered artifact is serialized, cached on disk or reused across Python versions (Section 7.11).
12. A Predicate implementation is part of contract identity. Changing evaluator code without changing the registry digest is a binding error (Section 3.4 and Section 7.10).
13. `CallRecord.output_snapshot` is the single, immutable, validated output value for a call. `UseResult.output`, business-field reads, cross-Node reads and Predicate Evidence binding all consume that same snapshot; no consumer re-reads or re-copies the Host reply.
14. v0.1 contains no backward-compatibility surface: no YAML Skill, YAML artifact, Compiler artifact, legacy `Check`, legacy `CallResult`, legacy `run_procedure` input or reserved-for-future adapter.

## 2. Relationship to Issue #13, PR #15, ADRs and the existing Runtime

### 2.1 PR #15 (separate prototype, out of scope)

PR #15 is an executable prototype on a different branch with a materially different authoring contract (`@node(entry=True)`, explicit `ctx.use(..., bind="name")`, generated-code trace only and a `BaseException` transfer signal). It remains OPEN / Draft and unchanged.

- PR #15 is not the v0.1 normative contract, not a merge target and not a source of v0.1 conventions or tests. v0.1 does not reuse `entry=True`, author-supplied `bind=`, `BaseException` transfer or a raw-`ModuleType` entrypoint.
- This design neither depends on PR #15 nor specifies its later disposition. Closing, rebasing or superseding PR #15 is not a v0.1 design requirement and MUST NOT block Phase A.
- No v0.1 artifact is derived from PR #15's prototype.

### 2.2 ADR relationship

- ADR 0001 remains the accepted baseline for the existing YAML `run_procedure` Runtime. This revision does not change it.
- ADR 0002 (repository tooling) is unaffected.
- ADR 0003 remains attached to PR #15's prototype history and is not modified by this revision.
- ADR 0004 records this new, independent Runtime design. It remains Proposed until an independent review accepts it. This document does not mark it accepted.
- There is no amendment relationship in code: the new Runtime does not extend, wrap, extract from or share state with the existing `ca_runtime` package. The two Runtimes are separate deliverables (Section 9.1).

### 2.3 Phase gates and authorization

The earlier revision required ca-agent-next #197 YAML end-to-end acceptance before any Python-native implementation could start. That sequencing rule was **withdrawn** by the previous revision and remains withdrawn.

**Phase A - independent Python-native v0.1 (this design).** After this design closes review and ADR 0004 is accepted by the maintainer, the maintainer authorizes Phase A. Phase A includes, in this repository only:

1. the new `ca_runtime_native` package: its own public model, `ExecutionKernel`, `PredicateEngine` and `HostPort` protocol;
2. the AST source pipeline (`SkillSource` -> parse -> validate -> lower -> register);
3. `SchemaRegistry`/`SchemaResolver` and deterministic `.pyi` tooling;
4. the Node Runtime and `run_nodes`;
5. the deterministic Fake Host and the committed MAS Create fixture artifacts;
6. the internal MAS Create Fake Host acceptance suite;
7. Linux and Windows CI on the exact head.

Phase A does **not** require ca-agent-next #197, YAML E2E, ca-agent-next integration, a real Owner/Provider, OpenAMSM, a 5GC or a UE. A Phase A Fake Host PASS is an internal authoring/runtime acceptance result and MUST NOT be reported as a real E2E PASS.

**Phase B - external integration.** The following remain separately gated, separately authorized and out of scope for Phase A:

1. ca-agent-next integration and any YAML E2E binding;
2. real Owner and Provider packages in a live deployment;
3. real OpenAMSM / 5GC / UE integration;
4. any release, tag or production-readiness claim.

Phase B requires its own explicit maintainer authorization and its own acceptance evidence. Completing Phase A does not authorize or imply Phase B.

Historical decision supersession: the 2026-12-09 Issue #13 comments that said implementation must wait for #197 were superseded by the previous revision and recorded in the Issue #13 body (updated with this revision so the phase-gate, scope and acceptance wording match this document); the Issue #13 comment thread records each revision head and its independent review results. The design-only restriction during the review rounds is a review-scope rule, not a permanent project gate.

The following remain not authorized by this document: merging PR #16, marking it Ready, approving or accepting ADR 0004, changing PR #15, ca-skills #105, ca-agent-next, the YAML E2E, CA-SL 1.6.0, Compiler `/2` or Owner MAS 1.6.0.

### 2.4 Scope boundary and independence rules

- Work in ca-runtime-next only.
- The new Runtime is a separate package and a separate execution path. The existing `ca_runtime` package, its `run_procedure` entry point, its `SkillContract`, `Check`, `CallResult` and its tests are not modified and are not a dependency.
- No YAML Skill, YAML artifact, Compiler artifact, CA-SL 1.6.0 artifact or earlier `procedure.py` is read, migrated, wrapped or tested for compatibility.
- No adapter, shim, deprecation path, dual authoring syntax or reserved extension hook for earlier APIs exists in v0.1.
- No edit to or dependency on ca-skills #105.
- No binding to the current YAML E2E, its acceptance scripts, or its release sequence.
- No MAS business logic in Runtime core.
- MAS Create is an external authoring and Fake Host acceptance fixture only.
- No change to the existing Runtime's Receipt, Evidence, CommitState, replay, authorization or Reconcile guarantees.
- This PR remains documentation/design only: no Runtime implementation or passing integration test is claimed.

## 3. Author-facing API

### 3.1 Minimal example

The example shows the public shape. `C` and `P` are namespaces of canonical binding aliases supplied by the Host-bound `NodeSkillContract`; they are not locally redefined Schemas or Predicates. The alias names in the example are fixture aliases fixed in Sections 7 and 14.1.

~~~python
from ca_runtime_native import CallStatus, Verdict, node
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

The Runtime enums are the new Runtime's own types (`ca_runtime_native.model`) and keep their established names and values:

- `CallStatus`: `OK`, `FAILED`, `DENIED`, `OUTCOME_UNKNOWN`.
- `CommitState`: `COMMITTED`, `NOT_COMMITTED`, `OUTCOME_UNKNOWN`.
- `Verdict`: `PASS`, `FAIL`, `UNKNOWN`.
- `RunStatus`: `SUCCEEDED`, `FAILED`, `SAFE_STOPPED`, `UNRESOLVED`.

There are no convenience properties such as `verdict.is_fail()` or `call_status.is_unknown()` in v0.1. Authors compare canonical enum members directly, for example `verdict is Verdict.FAIL` and `result.call_status is CallStatus.OUTCOME_UNKNOWN`.

`UseResult` exposes framework metadata and Schema-validated business output through one read-only view. It exposes exactly the fields listed below; `CallRecord.node_name`, `CallRecord.output_snapshot` and `CallRecord.output_digest` are audit-only and are not exposed directly (`output` is the read-only view over the snapshot). The fields are split into a **current-attempt** namespace and a **prior-mutation** namespace; the split is normative:

Current attempt (produced by this exact call id):

- `call_id: int` - stable, Run-scoped call identity (Section 8.1).
- `capability: Capability` - the exact canonical Capability object.
- `effect: CapabilityEffect` - `READ` or `MUTATION`.
- `call_status: CallStatus`.
- `dispatch_state: DispatchState` - `NOT_DISPATCHED`, `DISPATCHED` or `PRESUMED_DISPATCHED`.
- `commit_state: CommitState | None` - the verified commit state of the mutation initiated by **this call**. It is `None` for every READ and for every call with `dispatch_state is NOT_DISPATCHED`, including a deduplicated call. It is never copied from a prior mutation.
- `receipt: Receipt | None` - the verified Receipt of this call, never a prior call's Receipt.
- `commit_proof: CommitProof | None` - the verified proof of this call, never a prior call's proof.
- `mutation: MutationRecord | None` - the `MutationRecord` established for this call, never a prior record.
- `evidence: tuple[EvidenceRef, ...]` - raw Host EvidenceRef descriptors returned for this call (Section 8.5).
- `output: Mapping[str, object] | None` - the immutable, read-only validated output snapshot of this call (`CallRecord.output_snapshot`). It is `None` unless the call is `OK` (and, for a MUTATION, `COMMITTED`). It is a view over the exact stored snapshot, not a fresh copy.
- `reason: str | None` - stable machine-readable diagnostic, not a business field.
- `arguments_digest: str` - RFC 8785 SHA-256 of the dispatched arguments (audit only).

Prior mutation (only when the Host resolves a deduplication/reconcile hit against an earlier attempt; otherwise all `None`):

- `prior_mutation: MutationRecord | None` - the verified prior MutationRecord.
- `prior_commit_state: CommitState | None` - the verified state of `prior_mutation`.
- `prior_receipt: Receipt | None` - the prior verified Receipt.
- `prior_commit_proof: CommitProof | None` - a `CommitProof` with `source is ProofSource.PRIOR_MUTATION`.
- `prior_call_id: int | None` - `prior_receipt.call_id`; identifies the earlier call.
- `prior_invocation_id: str | None` - `prior_receipt.invocation_id`; identifies the earlier Invocation when it differs.

This split is fixed (P1-03): a deduplicated prior COMMITTED mutation is represented by `dispatch_state=NOT_DISPATCHED`, `call_status=FAILED`, `commit_state=None`, `mutation=None`, and `prior_commit_state=COMMITTED` with verified `prior_receipt`/`prior_commit_proof`.

Business output fields, as declared by the exact output SchemaRef, are readable only when the call is `OK` and only under the path refinement rules in Section 6.5. They are read from the same `output` snapshot; `UseResult` never consults a second store.

`ctx.input` is a read-only `RequestView` that implements `Mapping[str, object]` and attribute access for declared top-level fields. Values passed as Capability arguments or Predicate bindings are deep-copied into plain JSON-compatible structures at the boundary; the read-only view exists only so Skill code cannot mutate a stored result. Predicate evaluators receive the same deep-copied, read-only validation view, never a live Host object.

The names `call_id`, `capability`, `effect`, `call_status`, `dispatch_state`, `commit_state`, `receipt`, `commit_proof`, `mutation`, `prior_mutation`, `prior_commit_state`, `prior_receipt`, `prior_commit_proof`, `prior_call_id`, `prior_invocation_id`, `evidence`, `reason`, `arguments_digest`, `output`, `output_snapshot` and `output_digest` are reserved framework names and MUST NOT be declared as business output fields.

### 3.3 NodeSkillContract and bound metadata

`NodeSkillContract` is the Node-mode contract. It is constructed by the trusted Host binding step from canonical Owner/Provider metadata and test-fixture metadata. Runtime never imports `contract.py` and never executes it.

~~~python
@dataclass(frozen=True)
class NodeSkillContract:
    event_type: str
    request_schema: SchemaRef
    bindings: SkillBindings                 # Section 3.5: aliases + canonical objects
    predicate_registry: PredicateRegistry
    goal_predicates: tuple[PredicateRef, ...]
    max_actions: int | None
    schema_registry: SchemaRegistry
    contract_id: str                        # computed by build_node_skill_contract()

    # Convenience read-only views; the single source of truth is `bindings`.
    @property
    def capabilities(self) -> tuple[CapabilityBinding, ...]: ...        # bindings.capabilities
    @property
    def predicate_bindings(self) -> tuple[PredicateBinding, ...]: ...   # bindings.predicates


def build_node_skill_contract(...) -> NodeSkillContract:
    """Validate the binding inputs, freeze SkillBindings, and compute contract_id."""
~~~

Binding rules:

- `event_type` is a non-empty string and must equal the Host-validated `Invocation.event_type`.
- `request_schema` is a `SchemaRef` resolved through `schema_registry`; the request value MUST validate against it before any Node executes.
- `bindings` is a frozen `SkillBindings` (Section 3.5). It contains unique aliases, unique canonical `Capability` objects, unique `capability_id`/`callable_id` pairs, and a unique authored alias for every `PredicateRef`. Each `CapabilityBinding` carries its input SchemaRef, output SchemaRef, effect, Evidence guarantees, Receipt requirement, mutation key fields and private artifact slots.
- `predicate_registry` is immutable for the lifetime of a Run and resolves every `PredicateRef` used by the Skill. The registry snapshot digest is part of `contract_id`.
- `goal_predicates` is a non-empty tuple of unique `PredicateRef` values, each resolving to a `POSTCONDITION` contract and each present in `bindings.predicates`.
- `max_actions` is `None` or a positive `int`. The effective budget is fixed in Section 10.4.
- `schema_registry` is an immutable snapshot. `contract_id` is a stable digest over the canonical contract content (Section 7.5), including `bindings.digest()` and `predicate_registry.snapshot_digest()`.
- `build_node_skill_contract` MUST reject a caller-supplied `contract_id` that does not equal the recomputed digest. `register_skill` and `run_nodes` also recompute the digest; a mismatch is `CONTRACT_MISMATCH`.
- The contract does not contain the source text, the source path, the imported Skill module, or any author-declared Schema replacement.

### 3.4 Predicate contract, registry and evaluation (P1-09)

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
    binding_type: SchemaRef | None       # typing-only .pyi refinement; never constrains evaluator input or runtime validation


@dataclass(frozen=True)
class EvaluatorIdentity:
    package: str                    # distribution or fixture package name
    module: str
    qualname: str
    distribution_version: str | None
    source_sha256: str              # exact evaluator source artifact digest
    binding_schema_digest: str      # digest of `bindings_schema`


@dataclass(frozen=True)
class PredicateBinding:
    alias: str                      # authored name, e.g. MAS_CREATE_REQUEST_ADMITTED
    ref: PredicateRef               # exact canonical PredicateRef
    contract_digest: str            # digest of the resolved PredicateContract content


@dataclass(frozen=True)
class PredicateContract:
    ref: PredicateRef
    phase: PredicatePhase
    bindings_schema: SchemaRef
    evidence_slots: tuple[PredicateEvidenceSlot, ...]
    evaluator: PredicateEvaluator
    evaluator_identity: EvaluatorIdentity


PredicateEvaluator = Callable[[Mapping[str, object]], Verdict]


class PredicateRegistry(Protocol):
    def resolve(self, ref: PredicateRef) -> PredicateContract: ...
    def snapshot_digest(self) -> str: ...
~~~

Rules:

- `PredicateRef` is a typed immutable identifier, not an executable function supplied by Skill source. Duplicate or unknown references fail binding. `PredicateRef.predicate_id` MUST match the exact canonical ID string; prefix matching, case folding and fuzzy lookup are forbidden.
- `phase` is mandatory and is exactly `PRECONDITION` or `POSTCONDITION`. A `PRECONDITION` contract has no Evidence slots. A `POSTCONDITION` contract declares every required Evidence slot exactly once. There is no nullable phase and no legacy/unclassified contract.
- `bindings_schema` is mandatory and is an exact `SchemaRef` resolved through the contract's `SchemaRegistry`. The supplied keyword names MUST exactly match the properties of that Schema; missing, extra, duplicated or unresolvable bindings fail closed before the evaluator runs, and wrong value types fail closed in the substituted-value stage of the two-stage validation below. There is no "pass the keyword names through" mode.
- `ctx.precondition()` accepts only a `PRECONDITION` contract. `ctx.postcondition()` accepts only a `POSTCONDITION` contract. A phase mismatch is a binding error before evaluation.
- The evaluator is invoked with **exactly one positional argument**: an immutable `Mapping[str, object]` validated against `bindings_schema`. There is no positional-output calling convention, no keyword-argument calling convention and no Evidence-Map calling convention in v0.1, and no adapter that produces one.
- For each Evidence slot, the keyword argument with the slot name MUST be a `UseResult` whose `capability is slot.capability`, whose `call_status is CallStatus.OK`, and whose Evidence contains the exact `slot.guarantee`. The kernel verifies that Evidence, replaces the `UseResult` with the producing call's whole immutable `output_snapshot`, and validates that value against `slot.value_schema`. The evaluator therefore receives the whole validated output value under the slot name; it does not receive a nested field named after the slot. `slot.binding_type` is typing-only (Section 7.6).
- Binding validation has two stages: (1) **argument shape** - every keyword name is declared by `bindings_schema`, and every Evidence slot name is present exactly once with a `UseResult` of the exact Capability, OK status and guarantee; (2) **substituted value validation** - non-slot values are deep-frozen plain values, each slot value validates against `slot.value_schema`, and the resulting Mapping validates against `bindings_schema`, whose evidence-slot properties are declared with the same `value_schema` (never with `binding_type`).
- The evaluator is trusted pure code supplied by the bound contract package, not by Skill source. It may not dispatch Capabilities, perform I/O, mutate Runtime state, or call Reconcile.
- The evaluator MUST return exactly one `Verdict` member. Exception and invalid-result mapping is fixed in Section 11.1: an evaluator exception becomes `Verdict.UNKNOWN` with reason `CHECK_EXCEPTION`; any non-`Verdict` return is an `INVALID_CHECK_RESULT` protocol failure recorded as an invalid evaluation with no verdict. Neither case can produce `PASS` or a known business `FAIL`.
- `evaluator_identity` is mandatory. `PredicateRegistry.snapshot_digest()` covers every entry's `ref`, `phase`, `bindings_schema` ref+digest, Evidence slots, and `evaluator_identity` (Section 7.10). A resolved contract whose `ref` differs from the requested ref, or whose digest is not the one recorded in the `PredicateBinding`, fails binding with `PREDICATE_IDENTITY_MISMATCH`.
- `contract_digest` in `PredicateBinding` is the SHA-256 of the canonical JSON rendering of `(ref, phase, bindings_schema, evidence_slots, evaluator_identity)`; it is part of `SkillBindings.digest()`, so an implementation change is visible in `contract_id` before a Run starts.

### 3.5 C and P alias binding, `SkillBindings` and canonical identity (P1-02)

`C.NAME` and `P.NAME` are not runtime lookups. The validator resolves each source attribute to an exact bound object through one immutable structure:

~~~python
@dataclass(frozen=True)
class SkillBindings:
    capabilities: tuple[CapabilityBinding, ...]        # source-independent order
    predicates: tuple[PredicateBinding, ...]
    capability_aliases: Mapping[str, CapabilityBinding]  # frozen mapping
    predicate_aliases: Mapping[str, PredicateBinding]    # frozen mapping

    def capability(self, alias: str) -> CapabilityBinding | None: ...
    def predicate(self, alias: str) -> PredicateBinding | None: ...
    def digest(self) -> str: ...


def build_skill_bindings(
    *,
    capabilities: Iterable[CapabilityBinding],
    predicates: Iterable[PredicateBinding],
) -> SkillBindings: ...
~~~

Binding rules:

- An alias is `^[A-Z][A-Z0-9_]*$`, at most 128 characters, and unique within its namespace. The same spelling MAY exist once in `C` and once in `P`; it is two independent namespaces.
- A duplicate `C` alias, duplicate `P` alias, duplicate canonical `Capability` object, duplicate `capability_id`/`callable_id` pair, duplicate `PredicateRef`, or duplicate `predicate_id` is `ALIAS_DUPLICATE` / `CAPABILITY_DUPLICATE` / `PREDICATE_DUPLICATE` at contract build time. `build_skill_bindings` fails; the Run never starts.
- `C.NAME` resolves to exactly one `CapabilityBinding`. Its `.capability` MUST be the exact canonical object (object identity) present both in the contract and in `installed_capabilities` at run binding. A string ID, a computed attribute, a locally declared alias, or a second object with the same IDs is rejected.
- `P.NAME` resolves to exactly one `PredicateBinding`. The validator asks the registry to resolve `.ref` and requires `contract.ref == binding.ref` and `contract_digest(contract) == binding.contract_digest`. A name absent from `predicate_aliases`, a stale registry snapshot, a changed evaluator or a duplicate alias is rejected with `PREDICATE_ALIAS_UNKNOWN` / `PREDICATE_IDENTITY_MISMATCH` / `PREDICATE_REGISTRY_STALE`.
- A local alias cannot override a canonical binding. The source may not assign to `C` or `P`, may not `import` or define another `C`/`P`, may not shadow an alias name as a Node, local variable, parameter or imported symbol, and may not construct a `CapabilityBinding`, `PredicateRef` or `PredicateBinding`. The `from contract import C, P` line is a declaration only; any other import of `contract`, any wildcard import, and any alias rebinding is rejected.
- Alias resolution happens in `validate_skill`; the validated module records the resolved alias table digest. During lowering, each `C.NAME` is folded into its `LoweredCapture` and each `P.NAME` into its `LoweredPredicateSite`; `register_skill` resolves those dense table entries to the exact canonical `CapabilityBinding`/`PredicateBinding` and stores them in `RegisteredSkill` (Section 4.4). Runtime never performs a namespace attribute lookup for `C`/`P`.
- `SkillBindings.digest()` is the SHA-256 of the sorted canonical entries `(namespace, alias, canonical identity, contract digest, binding digest)`. It is part of `contract_id` and `module_id`. A contract with the same alias names but a different canonical object, evaluator digest, schema ref or phase produces a different digest and cannot be registered against a module lowered under the earlier binding set.
- `.pyi` generation consumes `SkillBindings` directly: `contract.pyi` emits `C`/`P` members in lexical alias order with types derived from `CapabilityBinding.output_schema` and the resolved `PredicateContract.bindings_schema`. It never invents an alias and never re-declares a Schema. Because the stub input is the frozen `SkillBindings`, generated stubs are deterministic across processes and hosts.

## 4. Source pipeline and module execution boundary (P1-01)

### 4.1 Source acquisition, limits and identity

A Skill source is supplied as data, never as an already imported module.

~~~python
class SourceOrigin(StrEnum):
    INSTALLED_PACKAGE = "INSTALLED_PACKAGE"   # trusted package metadata selected by the Host
    TEST_FIXTURE = "TEST_FIXTURE"             # deterministic repository test material


@dataclass(frozen=True)
class ParseLimits:
    max_bytes: int = 131_072
    max_lines: int = 4_096
    max_ast_nodes: int = 10_000
    max_ast_depth: int = 64
    max_nodes: int = 128
    max_captures: int = 256
    max_predicate_sites: int = 512
    max_edges: int = 1_024


DEFAULT_PARSE_LIMITS = ParseLimits()


@dataclass(frozen=True)
class SkillSource:
    skill_id: str
    module_name: str          # v0.1: exactly "procedure"
    source_text: str
    source_sha256: str        # lowercase hex SHA-256 of the exact UTF-8 bytes
    byte_length: int
    origin: SourceOrigin

    @classmethod
    def from_bytes(cls, skill_id: str, data: bytes, *, origin: SourceOrigin) -> SkillSource: ...
    @classmethod
    def from_text(cls, skill_id: str, text: str, *, origin: SourceOrigin) -> SkillSource: ...


def load_skill_source(
    skill_id: str,
    *,
    path: str,
    limits: ParseLimits = DEFAULT_PARSE_LIMITS,
) -> SkillSource: ...
~~~

Rules:

- `load_skill_source` reads exactly one explicitly named file. It does not scan directories, resolve packages, execute imports, follow a package `__init__`, or discover Skills. The path is selected by the Host/loader, not by the Runtime.
- The file is decoded as UTF-8 (a UTF-8 BOM is rejected). `byte_length`, line count and AST structure are checked against `ParseLimits` before expensive work. The byte length and SHA-256 digest are part of the source identity.
- `SkillSource.from_bytes`/`from_text` recompute the digest; a constructed `SkillSource` whose digest does not match its bytes is invalid. `from_bytes` rejects a BOM and non-UTF-8 bytes.
- `origin` is provenance only. `TEST_FIXTURE` sources and Schema definitions can never satisfy an `INSTALLED_PACKAGE` identity check.
- `skill_id` is the Host-selected Skill identity from trusted package metadata, not derived from the file path or directory name.
- The source text is the only author-controlled input to `parse_skill`. File-system and network access are not part of the pipeline.
- The complete module identity is `module_id = SHA-256(domain-separated: grammar_version, interpreter_tag, skill_id, source_sha256, contract_id, schema_registry.digest(), predicate_registry.snapshot_digest(), bindings.digest())`. It is recorded in `ValidatedSkillModule`, `LoweredSkillModule` and `RegisteredSkill` and re-derived at every stage.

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
| Load | bytes/path | `SkillSource` | No | Size, UTF-8, digest, single file, origin |
| Parse | `SkillSource` | `ParsedSkillModule` | No | `ast.parse`, structural limits, syntax location, tree digest |
| Validate | `ParsedSkillModule` + contract | `ValidatedSkillModule` | No | Closed grammar, Node graph, capture/dataflow, alias resolution, Schema refs, request/Predicate bindings, `.pyi` inputs, canonical `SkillBindings` digest |
| Lower | `ValidatedSkillModule` | `LoweredSkillModule` | No | AST digest revalidation, deterministic rewrite, docstring/import/decorator removal, dense capture and Predicate-site tables, `compile()`, Node code extraction, `ModuleImageVerifier` + `NodeCodeVerifier`, slot table, execution-image digest |
| Register | `LoweredSkillModule` + contract | `RegisteredSkill` | No (creates function objects; does not run them) | Contract/source/module identity, capture/site table resolution to exact canonical bindings, slot binding to canonical objects, `types.FunctionType` construction, callable shape assertions, frozen namespace digest, entry, Node table |
| Execute | `RegisteredSkill` + Host + Invocation | `RunResult` | Yes, through registered Node functions only | Request/budget/identity binding checks, kernel dispatch, terminal mapping |

No stage executes a module body. `compile()` translates AST to code objects without running them; `types.FunctionType` creates a function object without running its body; only `run_nodes` calls the functions.

The text `execute` in a diagnostic or report means "call the registered Node functions through the Node runner", never "import and run procedure.py".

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
    tree_digest: str
    diagnostics: tuple[Diagnostic, ...]   # empty when parse succeeded


@dataclass(frozen=True)
class SourceSpan:
    line: int
    column: int
    end_line: int
    end_column: int


@dataclass(frozen=True)
class CaptureDef:
    capture_id: int                       # deterministic source-order id
    node_name: str
    local_name: str
    capability: Capability
    binding: CapabilityBinding
    output_schema: SchemaRef
    site: SourceSpan


@dataclass(frozen=True)
class ValidatedNode:
    node_index: int                       # source order, 0-based
    name: str
    parameters: tuple[str, ...]           # exactly ("ctx",)
    body: tuple[ast.stmt, ...]            # validated body, decorator already detached
    capture_ids: tuple[int, ...]
    predicate_site_ids: tuple[int, ...]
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
class PredicateSite:
    site_id: int                          # deterministic source-order id
    node_name: str
    phase: PredicatePhase
    binding: PredicateBinding
    site: SourceSpan


@dataclass(frozen=True)
class ValidatedSkillModule:
    _construction_token: object
    source: SkillSource
    module_id: str
    contract_id: str
    bindings_digest: str
    schema_registry_digest: str
    predicate_registry_digest: str
    grammar_version: str
    interpreter_tag: str
    tree_digest: str                      # digest of `tree` as validated
    tree: ast.Module                      # deep copy; decorator-stripped, import declarations retained
    nodes: tuple[ValidatedNode, ...]
    entry: str
    graph: ControlFlowGraph
    captures: tuple[CaptureDef, ...]
    predicate_sites: tuple[PredicateSite, ...]
    binding_facts: tuple[BindingFact, ...]
    diagnostics: tuple[Diagnostic, ...]   # empty for a valid module
~~~

`ParsedSkillModule`, `ValidatedSkillModule`, `LoweredSkillModule` and `RegisteredSkill` are construction-guarded:

- Each type has a private module-level sentinel field. Its `__post_init__` rejects construction without that exact sentinel object (`_PARSE_TOKEN`, `_VALIDATE_TOKEN`, `_LOWER_TOKEN`, `_REGISTER_TOKEN`).
- Only `parse_skill`, `validate_skill`, `lower_skill` and `register_skill` construct them.
- A caller cannot build a `ValidatedSkillModule` from a `ModuleType`, a function, a dict, a pickle or a hand-written AST and pass it to `lower_skill`.
- The guard is a correctness boundary, not a Python security boundary. The design does not claim that hostile in-process Python cannot subvert it; v0.1 executes only trusted source (Section 12.4).

AST immutability and tamper detection (P1-01). Python `ast` nodes are mutable, so a frozen dataclass field does not make the tree immutable. The design therefore uses four mechanisms together:

1. **Deep copy at every artifact boundary.** `validate_skill` deep-copies the parsed tree before storing or mutating it; `lower_skill` deep-copies the validated tree before rewriting; `register_skill` never sees the tree. No two stages share mutable AST nodes.
2. **Canonical AST digest.** `tree_digest` is the SHA-256 of a deterministic AST serialization: `ast.dump(tree, annotate_fields=True, include_attributes=False)` encoded as UTF-8. `ValidatedSkillModule.tree_digest` is computed over the stored tree after validation.
3. **Revalidation at lowering.** `lower_skill` recomputes the digest of the deep copy it is about to rewrite and requires equality with `validated.tree_digest` **before** any rewrite. A tree mutated after validation produces `AST_DIGEST_MISMATCH` and no code object. The digest check and the `compile()` call operate on the same private copy inside one synchronous function; no caller code runs between them.
4. **Image/identity re-derivation at registration.** `register_skill` re-derives `module_id`, `contract_id`, registry digests and execution-image digest from the artifact and the supplied contract; any mismatch is `REGISTERED_SKILL_REQUIRED` / `CONTRACT_MISMATCH`.

Lowering never mutates the `ValidatedSkillModule`; the validated artifact remains reusable for diagnostics and `.pyi` generation after a successful or failed lowering.

### 4.4 Lowered and registered artifacts (P1-01, P1-07)

~~~python
@dataclass(frozen=True)
class CodeSlot:
    name: str                 # private global name, e.g. "_ca_enum_0"
    kind: str                 # "ENUM" (no Capability/Predicate/Token namespace slot exists)
    index: int                # deterministic slot order
    identity: str             # canonical ID/digest used for the namespace digest


@dataclass(frozen=True)
class LoweredCapture:
    capture_id: int           # dense table index: captures[i].capture_id == i
    node_name: str
    local_name: str
    capability_id: str        # exact canonical Capability.capability_id
    callable_id: str          # exact canonical Capability.callable_id
    output_schema: SchemaRef
    span: SourceSpan


@dataclass(frozen=True)
class LoweredPredicateSite:
    site_id: int              # dense table index: predicate_sites[i].site_id == i
    node_name: str
    phase: PredicatePhase
    predicate_id: str         # exact canonical PredicateRef.predicate_id
    contract_digest: str      # exact PredicateBinding.contract_digest
    span: SourceSpan


@dataclass(frozen=True)
class NodeCode:
    name: str
    code: CodeType            # unbound code object, no closure
    capture_ids: tuple[int, ...]
    predicate_site_ids: tuple[int, ...]
    allowed_attr_names: tuple[str, ...]  # exact LOAD_ATTR/LOAD_METHOD operand allowlist
    firstlineno: int


@dataclass(frozen=True)
class LoweredSkillModule:
    _construction_token: object
    skill_id: str
    module_id: str
    contract_id: str
    bindings_digest: str
    schema_registry_digest: str
    predicate_registry_digest: str
    grammar_version: str
    interpreter_tag: str
    source_sha256: str
    tree_digest: str                      # validated tree digest
    lowered_tree_digest: str              # digest of the rewritten tree that was compiled
    module_code: CodeType                 # module-level code object (never executed)
    node_codes: tuple[NodeCode, ...]      # source order, exactly one per Node
    captures: tuple[LoweredCapture, ...]  # dense capture table
    predicate_sites: tuple[LoweredPredicateSite, ...]  # dense Predicate-site table
    entry: str
    slot_table: tuple[CodeSlot, ...]
    exec_image_digest: str


@dataclass(frozen=True)
class NodeHandle:
    name: str
    index: int


@dataclass(frozen=True)
class RegisteredCapture:
    capture_id: int
    node_name: str
    local_name: str
    binding: CapabilityBinding           # exact canonical binding from the contract
    output_schema: SchemaRef


@dataclass(frozen=True)
class RegisteredPredicateSite:
    site_id: int
    node_name: str
    phase: PredicatePhase
    binding: PredicateBinding            # exact canonical binding from the contract
    contract: PredicateContract          # resolved and identity-checked contract


@dataclass(frozen=True)
class RegisteredSkill:
    _construction_token: object
    skill_id: str
    module_id: str
    source_sha256: str
    contract: NodeSkillContract
    contract_id: str
    schema_registry_digest: str
    predicate_registry_digest: str
    bindings_digest: str
    grammar_version: str
    interpreter_tag: str
    tree_digest: str
    lowered_tree_digest: str
    exec_image_digest: str
    module_code: CodeType
    node_codes: tuple[NodeCode, ...]
    slot_table: tuple[CodeSlot, ...]
    entry: NodeHandle
    nodes: tuple[tuple[NodeHandle, Callable[[NodeExecutionContext], object]], ...]
    captures: tuple[RegisteredCapture, ...]
    predicate_sites: tuple[RegisteredPredicateSite, ...]
    exec_namespace_digest: str
~~~

`LoweredSkillModule` is the complete, self-contained output of lowering. It contains the compiled code objects, the capture and Predicate-site tables that still have to be bound to canonical contract objects, the slot table, and every digest needed to prove that it was produced from the validated artifact and the same contract. It contains no Python function objects and no Host objects, so it cannot dispatch anything.

`LoweredSkillModule` carries the complete lowered form of every `CaptureDef` and `PredicateSite` from Section 4.3:

- `captures` has exactly one `LoweredCapture` per validated `CaptureDef`, in ascending `capture_id` order, and `captures[i].capture_id == i` is a normative invariant.
- `predicate_sites` has exactly one `LoweredPredicateSite` per validated `PredicateSite`, in ascending `site_id` order, and `predicate_sites[i].site_id == i` is a normative invariant.
- The lowered code calls `ctx._use(capture_id, ...)`, `ctx._precondition(site_id, ...)` and `ctx._postcondition(site_id, ...)` with those numeric ids. The id is an index into the corresponding dense table; there is no source-order inference, no bytecode introspection and no name lookup.
- `NodeCode.capture_ids` and `NodeCode.predicate_site_ids` list exactly the ids referenced by that Node's lowered code, in source order. They are an audit and verification table, not the only resolution path.

`RegisteredSkill` is the only accepted input to `run_nodes`. It is immutable and contains:

- the source identity and module identity;
- the exact `NodeSkillContract` and its immutable Schema/registry snapshots;
- the inferred entry Node handle;
- exactly one registered Node callable per validated Node, in source order;
- the resolved capture table and Predicate-site table;
- the digest of the injected execution namespace;
- the retained `module_code`, `node_codes`, `lowered_tree_digest` and `slot_table` needed to re-derive and re-verify the image and namespace digests.

Registration resolves every lowered table entry to an exact canonical object and refuses any mismatch:

| Lowered entry | Resolution at registration | Failure |
|---|---|---|
| `LoweredCapture.capture_id` | find the unique `CapabilityBinding` in `contract.bindings.capabilities` whose `capability` has exactly `(capability_id, callable_id)`; require `binding.output_schema == lowered.output_schema` | `CAPTURE_BINDING_UNRESOLVED` (missing/duplicate) or `CONTRACT_MISMATCH` (schema/identity mismatch) |
| `LoweredPredicateSite.site_id` | find the unique `PredicateBinding` in `contract.bindings.predicates` whose `ref.predicate_id` equals `lowered.predicate_id`; resolve it through `contract.predicate_registry`; require `phase`, `contract_digest` and resolved `ref` to match | `PREDICATE_SITE_BINDING_UNRESOLVED` / `PREDICATE_IDENTITY_MISMATCH` / `PREDICATE_PHASE_MISMATCH` |

Registration is the only step that creates callables. It performs, in order:

1. construction-token check;
2. re-derive `module_id`, `contract_id`, `bindings_digest`, registry digests and `interpreter_tag`; reject any mismatch;
3. re-derive `exec_image_digest` from the exact Section 4.6 Step 5 input list (`grammar_version`, `interpreter_tag`, `tree_digest`, `lowered_tree_digest`, `module_id`, `slot_table`, the digest-relevant capture-table fields, the digest-relevant Predicate-site-table fields and the per-node fields enumerated in Step 5); reject any mismatch;
4. resolve the capture and Predicate-site tables exactly as above and build `RegisteredCapture`/`RegisteredPredicateSite` tuples;
5. build the private execution globals by resolving every `CodeSlot` to the exact canonical object from the contract (Section 4.6);
6. create one `types.FunctionType` per `NodeCode` with `globals=exec_globals`, `name=node_name`, no defaults and no closure;
7. assert each function's `__code__`, `__globals__`, `__defaults__`, `__closure__`, `__kwdefaults__` and `__annotations__` match the expected shape;
8. freeze the namespace (no further writes), retain `module_code`, `node_codes`, `lowered_tree_digest` and `slot_table` in the artifact, compute `exec_namespace_digest` over the Node table, slot table, capture table and Predicate-site table, and return `RegisteredSkill`.

`callable` objects are never exposed to Skill source. Skill source receives only `ctx`; cross-Node access goes through lowered `ctx._read_output(capture_id, path)` calls. `RegisteredSkill` exposes the callables to the Node runner only; `run_nodes` is the only public entry that consumes it.

The runtime resolution path is fixed:

- `ctx._use(capture_id, ...)` looks up `registered.captures[capture_id]`, validates `capture_id == table.capture_id` (range and id check), and dispatches the binding's exact Capability. It stores the resulting `UseResult` in the Run-scoped capture store under `capture_id` (Section 9.5).
- `ctx._precondition(site_id, ...)` / `ctx._postcondition(site_id, ...)` look up `registered.predicate_sites[site_id]`, check the table id and the expected phase, and evaluate `site.contract` with the author-supplied bindings.
- `ctx._read_output(capture_id, path)` reads the producing call through the capture table and returns the value from that call's unique output snapshot (Section 8.2). It never re-executes a call and never reads a second store.
- An out-of-range id, a table/id mismatch, a capture in the wrong Node, or a phase mismatch is a Runtime protocol failure (`EXEC_IMAGE_INVALID` / `PREDICATE_PHASE_MISMATCH`) and terminates the Run as `FAILED`.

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

### 4.6 Lowering, compilation and image verification (P1-01, P1-08)

This subsection is the complete answer to "how does a validated Node become an executable callable without executing the Skill module?" and fixes the two image verifiers required by P1-08.

**Step 1 - deterministic rewrites.** `lower_skill` deep-copies `ValidatedSkillModule.tree`, verifies `tree_digest`, then applies only these rewrites:

| Source form | Lowered form (private, not author API) |
|---|---|
| `name = ctx.use(C.NAME, k=v, ...)` | `name = ctx._use(<capture_id>, k=v, ...)`; the `C.NAME` reference is folded into the `LoweredCapture` and disappears |
| `ctx.precondition(P.NAME, ...)` | `ctx._precondition(<predicate_site_id>, ...)`; the `P.NAME` reference is folded into the `LoweredPredicateSite` and disappears |
| `ctx.postcondition(P.NAME, ...)` | `ctx._postcondition(<predicate_site_id>, ...)`; same folding |
| `ctx.next(node)` | `return ctx._next(<target_index>)` |
| `ctx.succeed()` | `return ctx._terminal("SUCCEED", None)` |
| `ctx.fail(reason)` | `return ctx._terminal("FAIL", <reason>)` |
| `ctx.unknown(reason)` | `return ctx._terminal("UNKNOWN", <reason>)` |
| `ctx.stop()` | `return ctx._terminal("STOP", None)` |
| `Verdict.MEMBER` / `CallStatus.MEMBER` / `CommitState.MEMBER` | `_ca_enum_<n>.MEMBER` global-slot reference |
| `other_node.assignment.field` | `ctx._read_output(<capture_id>, ("field",))` |
| `ctx.input.field` | `ctx._read_input(("field",))` |
| `@node` decorator | removed; registration comes from the validated Node table |
| allowed import statements | removed; the declared names are replaced by slots or are unused |
| optional module docstring | removed (Step 2) |

The rewrite never synthesizes a `FunctionDef`, `Module`, `arguments` or `comprehension` node from scratch. It mutates a deep copy of the version-native parsed tree, so the node fields always match the running interpreter. This is the grammar-version boundary: lowering only edits expressions, call arguments, decorator lists, import lists, statement tails and the module docstring.

**Step 2 - assemble the execution image.** The lowered module body contains only the Node `FunctionDef`s in source order. Module-level statements are rejected by validation. The optional module docstring is **stripped from the lowered tree** (it remains part of the validated source and the validated `tree_digest`, but it is not part of the compiled image). Lowering additionally clears `decorator_list`, `returns`, every `arg.annotation` and every default. The resulting `ast.Module` is the only thing that reaches `compile()`.

The docstring rule is normative because it changes the module-image shape:

- Validation accepts an optional module docstring as the first module statement.
- Lowering removes that docstring node entirely, so the compiled module contains no docstring constant and no `NOP` for it.
- `lowered_tree_digest` is computed over the stripped tree; `tree_digest` remains the digest of the validated tree including the docstring.
- The module-image verifier therefore expects exactly the docstring-free shape below; a retained docstring is `MODULE_IMAGE_INVALID`.

**Step 3 - compile without executing.**

~~~python
module_code = compile(
    lowered_tree,
    filename=f"<skill:{source.skill_id}>",
    mode="exec",
    flags=0,
    dont_inherit=True,
    optimize=2,
)
~~~

`compile()` translates the tree to code objects. It does not run the module body, does not apply decorators, does not evaluate annotations, does not import anything and does not write a `__pycache__` entry. `dont_inherit=True` prevents caller `__future__` flags from changing semantics. `optimize=2` removes docstrings and asserts; assertions are already rejected by the grammar, so this only makes the image deterministic.

**Step 4 - extract Node code objects and run the two verifiers.** The extraction has exactly two scopes, and they are verified by two different verifiers. Conflating them is the P1-08 defect; v0.1 fixes the scopes explicitly.

**4a. `ModuleImageVerifier` (module container only; never executed).** The module code object is the compiler-produced container for the Node code objects. It is verified structurally but is never called. For CPython 3.11, its instruction sequence MUST be exactly:

| Order | Instruction | Operand rule |
|---:|---|---|
| 1 | `RESUME` | `arg == 0` |
| 2..(3N+1) | per Node in source order: `LOAD_CONST` `MAKE_FUNCTION` `STORE_NAME` | `LOAD_CONST` operand is the index of exactly that Node's code object in `co_consts`; `MAKE_FUNCTION` arg is `0`; `STORE_NAME` operand is the index of exactly that Node's name in `co_names` |
| last two | `LOAD_CONST` `RETURN_VALUE` | `LOAD_CONST` operand is the index of the only `None` constant |

Additional module-image requirements:

- `co_argcount == 0`, `co_posonlyargcount == 0`, `co_kwonlyargcount == 0`, `co_nlocals == 0`, `co_flags == 0`, `co_freevars == ()`, `co_cellvars == ()`.
- `co_names` equals the declared Node names in source order; no `__name__`, no import name, no helper name.
- `co_consts` contains exactly the Node `CodeType` values in source order plus one trailing `None`; no other constant, no string, no tuple.
- No `NOP`, `IMPORT_*`, `LOAD_BUILD_CLASS`, `STORE_GLOBAL`, `SETUP_*` or any opcode outside the table above.
- A failure is `MODULE_IMAGE_INVALID`. `module_code` is retained only as the verified container for extraction; nothing executes it.

**4b. `NodeCodeVerifier` (each extracted callable).** Each Node code object must satisfy all of:

- `co_name` equals the Node name, and the Node code contains no nested `CodeType` (nested code objects belong only to the module container and are validated by `ModuleImageVerifier`; a nested `CodeType` in a Node is `NODE_IMAGE_INVALID`);
- `co_argcount == 1`, `co_posonlyargcount == 0`, `co_kwonlyargcount == 0`, `co_varnames[0] == "ctx"`;
- `co_flags` has none of `CO_VARARGS`, `CO_VARKEYWORDS`, `CO_GENERATOR`, `CO_COROUTINE`, `CO_ASYNC_GENERATOR`, `CO_NESTED`;
- `co_freevars == ()` and `co_cellvars == ()` (no closures, no cells);
- `co_consts` contains no `CodeType`, and every constant is `None`, `bool`, `int`, `float`, `str`, `bytes` or a tuple of those (no mutable literal, no foreign object);
- the opcode stream uses only the CPython 3.11 allowlist below; any other opcode is `NODE_IMAGE_INVALID`;
- every `LOAD_GLOBAL` operand (masked `arg >> 1`) indexes a `co_names` entry that is a declared `ENUM` slot name from `slot_table`; the push-null bit (`arg & 1`) MUST be `0`; `STORE_GLOBAL`, `DELETE_GLOBAL`, `LOAD_NAME`, `STORE_NAME` and `DELETE_NAME` are forbidden;
- every `LOAD_ATTR`, `LOAD_METHOD` operand name is in `NodeCode.allowed_attr_names`; `STORE_ATTR` and `DELETE_ATTR` are forbidden;
- every `KW_NAMES` operand indexes a constant tuple of `str` and every keyword is a validated keyword of that call site;
- every jump is forward (`target > instruction offset`) and lands on an instruction boundary inside the same code object; `JUMP_BACKWARD` and every backward conditional jump are forbidden;
- `PUSH_NULL` is forbidden; every `CALL` is immediately preceded by `PRECALL` with the same argument count, and the call target is exactly one of the lowered private `ctx` methods (`_use`, `_precondition`, `_postcondition`, `_read_output`, `_read_input`, `_next`, `_terminal`); a call to a global, a token class, a helper or any other object is `NODE_IMAGE_INVALID`;
- `IMPORT_NAME`, `IMPORT_FROM`, `IMPORT_STAR`, `LOAD_BUILD_CLASS`, `LOAD_ASSERTION_ERROR`, generator/coroutine/async opcodes and exception-table opcodes are forbidden.
- Normative call pattern: every accepted call begins with `LOAD_FAST 0` (the `ctx` parameter) immediately followed by `LOAD_METHOD <one of the allowed lowered private method names>`, with no instruction between them; arguments are built from the allowed load/constant/container opcodes; keyword names appear only through `KW_NAMES`; `CALL` immediately follows the matching `PRECALL`. A nested lowered call (for example `ctx._use(0, x=ctx._read_input(("x",)))`) is checked by the same rule at its own position, so its own `LOAD_FAST 0`/`LOAD_METHOD` pair is validated recursively.

The CPython 3.11 Node-code opcode allowlist is exactly:

| Group | Allowed opcodes |
|---|---|
| Prefix | `EXTENDED_ARG` (only as a prefix to another allowed instruction; the verifier applies the standard folded operand, so a large literal index is still checked against its real operand) |
| Frame / stack | `RESUME`, `POP_TOP`, `COPY`, `SWAP` |
| Locals / constants / globals / attributes | `LOAD_FAST`, `STORE_FAST`, `LOAD_CONST`, `LOAD_GLOBAL`, `LOAD_ATTR`, `LOAD_METHOD` |
| Calls | `KW_NAMES`, `PRECALL`, `CALL` |
| Operators | `UNARY_POSITIVE`, `UNARY_NEGATIVE`, `UNARY_NOT`, `BINARY_OP`, `BINARY_SUBSCR`, `IS_OP`, `COMPARE_OP` |
| Container literals | `BUILD_LIST`, `BUILD_TUPLE`, `BUILD_MAP`, `BUILD_CONST_KEY_MAP`, `LIST_EXTEND` |
| Control flow | `JUMP_FORWARD`, `POP_JUMP_FORWARD_IF_FALSE`, `POP_JUMP_FORWARD_IF_TRUE`, `JUMP_IF_FALSE_OR_POP`, `JUMP_IF_TRUE_OR_POP` |
| Return | `RETURN_VALUE` |

`DICT_UPDATE`, `MAP_ADD`, `SET_UPDATE` and `TUPLE_EXTEND` are not in the allowlist because mapping/sequence unpacking and set literals are rejected by the grammar; a valid lowered image cannot contain them.

`NodeCode.allowed_attr_names` is not free-form: `lower_skill` derives it from the validated Node body as the sorted union of (a) the lowered private method names actually used (`_use`, `_precondition`, `_postcondition`, `_read_output`, `_read_input`, `_next`, `_terminal`) and (b) every attribute name read in the validated source (for example `call_status`, `dispatch_state`, `commit_state`, `receipt`, `commit_proof`, `mutation`, `prior_mutation`, `prior_commit_state`, `prior_receipt`, `prior_commit_proof`, `prior_call_id`, `prior_invocation_id`, `evidence`, `reason`, `call_id`, `capability`, `effect`, `output`, or a validated business field name). The verifier rejects any operand name outside that set, so a code object cannot reach an undeclared attribute even if a malicious byte stream is substituted.

**Version pin for both verifiers.** v0.1 supports exactly CPython 3.11 (Section 7.11). The opcode tables above are the CPython 3.11 tables. `parse_skill` performs the first exact-tag check before any parsing work, and every later pipeline stage (`validate_skill`, `lower_skill`, `register_skill`, `prepare_skill`, `run_nodes`) re-checks the tag and fails with `INTERPRETER_MISMATCH` before doing that stage's work; there is no multi-minor opcode matrix, no 3.12/3.13 mode and no provisional support statement in v0.1. A future minor requires a new design revision and an updated verifier table; it is not an implementation option. This closes the P1-08 scope ambiguity and P2 clarification (3).

**Step 5 - assemble `LoweredSkillModule`.** The capture table and the Predicate-site table are built in ascending validated id order and must be dense (`captures[i].capture_id == i`, `predicate_sites[i].site_id == i`). The slot table is built in deterministic order: enum classes in first-use order (`Verdict`, `CallStatus`, `CommitState`, each at most once). No token slot exists, because every transfer and terminal form is lowered to a private `ctx` method. `exec_image_digest` is the SHA-256 of a domain-separated encoding of `grammar_version`, `interpreter_tag`, `tree_digest`, `lowered_tree_digest`, `module_id`, the slot table, the capture table, the Predicate-site table and, for each node code, `(co_name, co_code, co_consts, co_names, co_varnames, co_flags, allowed_attr_names)`. The capture table is hashed by exactly `(capture_id, node_name, local_name, capability_id, callable_id, output_schema ref + digest)` and the Predicate-site table by exactly `(site_id, node_name, phase, predicate_id, contract_digest)`; `span` is diagnostic only and does not participate. `NodeCode.capture_ids`, `predicate_site_ids` and `firstlineno` are retained for structural verification but are not digest inputs. `RegisteredSkill` retains these exact digest-relevant fields, so the digest is literally re-derivable from the registered artifact. The digest never depends on `repr`, object addresses or dict iteration order.

**Step 6 - inject canonical bindings at registration, not at lowering.** Lowering does not need the contract object; it needs only the immutable binding snapshot recorded by validation (`bindings_digest`, slot identities, capture/site canonical ids). `register_skill(lowered, contract=...)` performs the injection:

| Slot kind | Bound value |
|---|---|
| `ENUM` | the exact enum class `Verdict` / `CallStatus` / `CommitState` |

No `CAPABILITY`, `PREDICATE_REF` or `TOKEN` global slots exist in v0.1: every `C.NAME` is folded into a capture id, every `P.NAME` into a Predicate-site id, and every transfer/terminal into a private `ctx` method call, so lowered code never performs a namespace lookup for a Capability, Predicate or token class. This keeps the execution namespace minimal and removes a spoofing surface.

The execution globals are a fresh private `dict` containing exactly:

- `__name__` = `SkillSource.module_name`, `__doc__` = `None`, `__package__` = `""`;
- `__builtins__` = a fresh empty `dict` (the grammar's allowed builtins are none; `True`, `False`, `None` are keywords);
- the slot entries above, bound by identity to the canonical objects;
- nothing else. There is no `HostPort`, no kernel, no `ctx`, no `os`, no `sys`, no import machinery.

Then one callable per Node is created:

~~~python
function = types.FunctionType(
    node_code.code,
    exec_globals,
    name=node_code.name,
    argdefs=None,
    closure=None,
)
~~~

`FunctionType` creates a function object; it does not execute the body. Registration asserts `function.__code__ is node_code.code`, `function.__globals__ is exec_globals`, `function.__defaults__ is None`, `function.__closure__ is None`, `function.__kwdefaults__ is None` and `function.__annotations__ == {}`. After the last function is created, `exec_globals` is never mutated again; `exec_namespace_digest` is computed from the slot table, capture table, Predicate-site table and canonical identities, not from object addresses.

**Step 7 - annotations, defaults and decorators.**

- Node parameter and return annotations are rejected by the validator (`NODE_SIGNATURE_INVALID`); they are not evaluated. Lowering also clears any annotation field defensively.
- Default values, keyword-only parameters, positional-only markers, `*args` and `**kwargs` are rejected. No default is ever evaluated at registration.
- `@node` is the only accepted decorator and it is removed from the AST before compilation. No decorator is applied by `importlib` or by `types.FunctionType`.
- Because annotations and defaults are gone, creating the function object cannot invoke author code.

**Step 8 - why module-level code, decorator side effects and Skill-module imports cannot happen.**

1. The module is never passed to `importlib`, `runpy`, `exec()` or `eval()`. `compile()` does not execute.
2. The lowered tree has no module-level statements other than Node definitions; validation rejects any other module-level node before lowering, and the optional module docstring is stripped.
3. No decorator survives to compilation; `node` is a static declaration consumed by the validator.
4. No annotation or default expression survives to compilation, so function-object creation evaluates no author expression.
5. `procedure.py` and `contract.py` never enter `sys.modules`; the pipeline test snapshots `sys.modules` before and after and asserts that the pipeline created no `procedure`, `contract` or `ca_runtime` entry (Section 14.2 item 7).
6. No `.pyc` is produced; a test asserts the source directory is unchanged after parse/validate/lower/register.
7. `__builtins__` is empty, so even an unexpected lowered global call has nothing to resolve except the declared slots.

These are correctness guarantees for trusted source, backed by tests. They are not a sandbox claim (Section 12.4).

**Step 9 - alternative considered: AST interpreter.** A pure interpreter was considered and rejected for v0.1. It would introduce a second execution semantics for expressions, comparisons, attribute access and exception behavior, and the Node runner would then have to reproduce CPython semantics for every accepted form. Compiling the closed, validated subset keeps exact Python evaluation semantics for the allowed expressions while the grammar and the two image verifiers keep the same pre-execution guarantee. The interpreter alternative does not remove any validation requirement; it only adds a semantics-maintenance burden. If a future requirement needs bounded execution or untrusted source, a separate instrumented interpreter or an OS isolation boundary must be designed (Section 12.3).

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
6. Capability aliases, `capability_id` values and `callable_id` values are unique; `SkillBindings.digest()` equals `registered.bindings_digest`.
7. Every `goal_predicates` ref resolves to a `POSTCONDITION` contract, is unique, and is present in `contract.bindings.predicates`.
8. The contract `schema_registry.digest()` and `predicate_registry.snapshot_digest()` equal `registered.schema_registry_digest` and `registered.predicate_registry_digest`, and all three equal the values folded into `registered.module_id`.
9. `registered.interpreter_tag == current_interpreter_tag()` and `registered.grammar_version == GRAMMAR_VERSION`; a mismatch is `BINDING_ERROR:INTERPRETER_MISMATCH` before any Node runs.
10. The Node table contains exactly the validated Nodes, the entry exists, and every transfer target is present.
11. `registered.exec_image_digest` and `registered.exec_namespace_digest` are re-derived from the retained artifact fields (Section 4.4), using the same digest-relevant capture/site fields and per-node field list as Section 4.6 Step 5, and the contract; the retained `module_code`/`node_codes` are re-verified structurally and by both verifiers, and `captures`, `predicate_sites` and `slot_table` are re-checked against the contract; any mismatch means the registered artifact was tampered with (`EXEC_IMAGE_INVALID`).

`run_nodes` MUST reject a raw `ModuleType`, a `FunctionType`, a path string, a `ValidatedSkillModule`, a `LoweredSkillModule`, or any object that does not carry the `RegisteredSkill` token. There is no compatibility overload that accepts a module, a path, a YAML artifact or a partially validated artifact.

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

Enforcement is layered, not merely documented: validation rejects the module-level node; lowering compiles a tree that contains only `FunctionDef`s; registration creates functions from code objects and never runs a module body. A test asserts that no module-level assignment, no decorated callable, no imported Skill module and no `sys.modules` entry exist after the full pipeline.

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
| `ALIAS_DUPLICATE` / `CAPABILITY_DUPLICATE` / `PREDICATE_DUPLICATE` | Contract build | Duplicate alias, Capability or PredicateRef |
| `PREDICATE_ALIAS_UNKNOWN` / `PREDICATE_PHASE_MISMATCH` / `PREDICATE_IDENTITY_MISMATCH` / `PREDICATE_REGISTRY_STALE` | Validate | `P.NAME` unbound, wrong phase, changed evaluator/contract digest, stale registry |
| `SCHEMA_REF_UNKNOWN` / `SCHEMA_FIELD_UNKNOWN` / `SCHEMA_TYPE_MISMATCH` | Validate | Schema resolution or field/type failure |
| `SCHEMA_LOCATION_AMBIGUOUS` / `SCHEMA_UNSUPPORTED_KEYWORD` / `SCHEMA_DIALECT_UNSUPPORTED` | Validate | Ambiguous nested location, unsupported keyword for static typing, non-2020-12 dialect |
| `SCHEMA_REFINEMENT_REJECTED` / `SCHEMA_REFINEMENT_UNPROVABLE` | Contract build | Fixture Schema relaxes or cannot be proven to refine its base |
| `SCHEMA_URI_FORBIDDEN` / `SCHEMA_REMOTE_REF_FORBIDDEN` | Contract build / resolve | Remote or unauthorized Schema URL |
| `BINDING_NOT_DOMINATING` / `BINDING_AMBIGUOUS` / `BINDING_STATUS_UNAVAILABLE` | Validate | Capture/dataflow failure |
| `CAPABILITY_ARGUMENT_INVALID` | Validate / pre-dispatch | Argument mismatch against input Schema |
| `EVALUATOR_UNTRUSTED_IMPORT` | Validate | Predicate evaluator not from bound registry |
| `AST_DIGEST_MISMATCH` | Lower | Validated AST changed between validation and lowering |
| `MODULE_IMAGE_INVALID` | Lower | Module container shape, names or consts differ from the exact expected compiler image (including a retained docstring) |
| `NODE_IMAGE_INVALID` | Lower | Node code shape, opcode, operand, jump or attribute allowlist violated |
| `EXEC_IMAGE_INVALID` | Lower/Register | Execution-image digest, capture/site table or slot identity mismatch |
| `CAPTURE_BINDING_UNRESOLVED` / `PREDICATE_SITE_BINDING_UNRESOLVED` | Register | A lowered capture/site id does not resolve to exactly one canonical binding/contract |
| `REGISTERED_SKILL_REQUIRED` / `RAW_MODULE_REJECTED` | Execute | Entry contract violation |
| `CONTRACT_MISMATCH` / `BUDGET_INVALID` / `CAPABILITY_NOT_INSTALLED` / `INTERPRETER_MISMATCH` | Execute binding | Pre-run binding failure |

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
        return ctx._next(3)          # target index for `unresolved`
    return ctx._next(2)              # target index for `validate_subscription`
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

- `ctx.succeed()` returns a terminal success token unconditionally. The kernel's `finish` step applies blocker priority and the Goal gate: a blocked Run returns the blocker status, and a failed/absent Goal yields `FAILED` with `INCOMPLETE_GOAL_CHECKS` / `STALE_GOAL_CHECK`. A success request is never a protocol failure and never becomes `NODE_RETURNED_WITHOUT_TRANSFER`.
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
- Values are read-only views over the producing call's unique `CallRecord.output_snapshot` (Section 8.2). A read creates no second store and no per-consumer copy; mutating a prior Node's output is forbidden, and assignment to a field is not part of the grammar.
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
10. For a cross-Node business-field read, compute the OK-refinement fact over the combined CFG: the read is accepted only if every path from the producer assignment to the read block passes a recognized `call_status is CallStatus.OK` guard for that exact capture (Section 6.5). A producer Node whose non-OK paths transfer to terminal Nodes or to Nodes that cannot reach the reader therefore establishes the OK fact for downstream readers.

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

The same fact crosses Node edges. A business-field read of `producer_node.binding.field` in a later Node is accepted only when every path in the combined CFG from the producer assignment to the read passes an `OK` guard for that exact capture. The producer Node's non-OK branches MUST therefore route to terminal Nodes or to Nodes that cannot reach the reader; the MAS Create fixture uses exactly this pattern (every Node routes a non-OK result to `failed`/`unresolved`/`safe_stopped`, so later Nodes see only OK-proven captures). A read whose path is not OK-proven is `BINDING_STATUS_UNAVAILABLE`.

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
    def __call__(self, ctx: NodeExecutionContext) -> NoReturn: ...
    context: UseResult[MasScCreateSmContextOutput]

create_context: _CreateContextNode

def admit_request(ctx: NodeExecutionContext) -> NoReturn: ...
~~~

Generation rules:

- Output is deterministic: stable ordering by source order for Nodes, lexical order for aliases, exact schema digests in a header comment.
- Types are derived from the resolved JSON Schemas: `string -> str`, `integer -> int`, `number -> float`, `boolean -> bool`, `array -> tuple[...]` or `list[...]` per declared item type, `object` with closed properties -> `TypedDict`, enum/const -> `Literal`, required/optional -> `NotRequired`.
- Nested fields are typed from their `SchemaLocation`, not from a new `SchemaRef`. For example, `decoded.header.pduSessionIdentity` is typed by `SchemaLocation(<NAS Decode output ref>, "/properties/header/properties/pduSessionIdentity")` and emits `int`; `create_context.context` is typed by the Owner `SC.CREATE_SM_CONTEXT` output location (its own `context` object with `lifecycle`/`session_keys`/`sm_context_ref`), not by the MAS Context projection. The projection types only the Goal Predicate slot at call 15 (Section 13.2). An inline field with `FieldStatus.OPEN` emits `Mapping[str, object]` and cannot be used for business `PASS` logic without a refinement.
- The stub header records the root `SchemaRef` plus the digest of every resolved location used; a base Schema digest change invalidates the stub.
- `UseResult[T]` exposes framework metadata plus the typed business fields of `T`. It does not create a second Schema definition; it is a view over the canonical SchemaRef.
- `.pyi` generation is a tooling step, never a runtime import. Drift is detected by regenerating and comparing bytes in CI. A mismatch fails the check; it does not affect Run behavior.
- Generated stubs MUST NOT include invented fields, duplicate Schema content for canonical objects, or definitions that contradict `SchemaRegistry`.
- `generate_contract_stub(contract, resolver) -> str` and `generate_skill_stub(validated, *, contract, resolver) -> str` are the fixed tooling entry points. They do not require an imported module.

## 7. Schema registry, nested locations and canonical resolution (P1-02, P2-01, P2-02)

### 7.1 SchemaRef, SchemaDefinition and dialect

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
    dialect: str                # exactly "https://json-schema.org/draft/2020-12/schema"
    digest: str                 # lowercase sha256 of RFC 8785-canonical JSON bytes
    document: Mapping[str, object]   # immutable/config-frozen JSON Schema mapping
~~~

Rules:

- Identity is `(schema_id, version)` and nothing else. A display name, file path or Python class is not an identity.
- `canonical_uri` MUST equal the published `$id` and MUST contain the same version. `resolve_named` is a bounded convenience lookup over the same registry; it is not an alternate identity.
- `dialect` MUST be exactly JSON Schema 2020-12. A document with another `$schema`, no `$schema` in a pinned canonical source, or a dialect keyword set outside 2020-12 is `SCHEMA_DIALECT_UNSUPPORTED` at registry construction.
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

    def resource_uris(self) -> frozenset[str]: ...
~~~

- The registry is immutable after construction. There is no `register()` method on a live registry.
- `digest()` is the SHA-256 of the sorted canonical `(ref, origin, dialect, digest)` entries. It is part of `NodeSkillContract.contract_id` and `ValidatedSkillModule.module_id`.
- Unknown ref, unknown canonical URI and duplicate conflict are binding errors, never a default Schema.
- A registry MAY be assembled from pinned Owner/Provider package Schemas and fixture-local Schemas, but the origin of every entry is explicit.
- `resource_uris()` is the complete set of absolute URIs that `$ref` may target. It is the allowlist passed to the JSON Schema referencing layer; nothing outside it can be loaded (Section 7.9).

### 7.3 SchemaLocation and nested inline schemas

The pinned Provider NAS Decode output has inline `header`, `projection` and `qosRules.items` objects; the pinned Owner `SC.CREATE_SM_CONTEXT` input has an inline `sNssai` object. Those inline schemas have no independent `$id`, so they cannot be represented as a `SchemaRef`. `field_schema(ref) -> SchemaRef` is therefore replaced by a typed location.

~~~python
@dataclass(frozen=True)
class ValidationErrorView:
    instance_path: str       # JSON-Pointer-like path inside the value
    keyword: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[ValidationErrorView, ...] = ()


@dataclass(frozen=True, order=True)
class SchemaLocation:
    root: SchemaRef          # exact canonical root identity; never changes
    pointer: str = ""        # RFC 6901 JSON Pointer; "" is the root schema

    def child(self, token: str) -> "SchemaLocation":
        """Append one RFC 6901 reference token with ~0/~1 escaping."""


@dataclass(frozen=True)
class ResolvedSchema:
    location: SchemaLocation
    declaring_ref: SchemaRef          # document that actually declares the resolved node
    schema: Mapping[str, object]      # immutable resolved subschema ($ref transparent)


class FieldStatus(StrEnum):
    DECLARED = "DECLARED"
    ABSENT = "ABSENT"
    OPEN = "OPEN"                # inside an object that admits unknown properties
    AMBIGUOUS = "AMBIGUOUS"      # union/allOf branches disagree
    UNSUPPORTED = "UNSUPPORTED"  # keyword cannot be statically typed


@dataclass(frozen=True)
class FieldLookup:
    status: FieldStatus
    location: SchemaLocation | None


class SchemaResolver(Protocol):
    def resolve(self, ref: SchemaRef) -> SchemaDefinition: ...

    def locate(self, location: SchemaLocation) -> ResolvedSchema: ...

    def field_schema(self, parent: SchemaLocation, name: str) -> FieldLookup: ...

    def item_schema(self, parent: SchemaLocation) -> FieldLookup: ...

    def validate(self, location: SchemaLocation, value: object) -> ValidationResult: ...

    def digest(self) -> str: ...
~~~

Resolution rules:

- `root` locks the version. Every location is resolved against exactly the document registered for `(root.schema_id, root.version)`; a pointer can never cross into a different version of the same `$id`.
- `pointer` is RFC 6901 with `~0`/`~1` escaping. `""` addresses the root. `SchemaLocation.child("sNssai")` is deterministic and is the only way the validator builds a nested location.
- `locate` walks the pointer token by token. At each step, if the current subschema is a `$ref` object (possibly with annotation-only keys `title`, `description`, `$comment`), the resolver dereferences it in place and continues the remaining pointer in the referenced schema. `ResolvedSchema.declaring_ref` records which registered document declared the final node. This makes `$ref` transparent while preserving one canonical root identity.
- `$ref` MUST resolve to a document in `resource_uris()` or to a local pointer in the same document. A remote URL, a file path, an unregistered `urn:` or a different registry snapshot is `SCHEMA_URI_FORBIDDEN` / `SCHEMA_REMOTE_REF_FORBIDDEN`. `$ref` chains are bounded to 16 dereferences and must be acyclic.
- `$anchor`, `$dynamicRef`, `$recursiveRef` and `unevaluatedProperties` are not supported for static field typing in v0.1 and produce `SCHEMA_UNSUPPORTED_KEYWORD` when a source read depends on them. They are not silently ignored.
- `field_schema(parent, name)` returns `DECLARED` with the child location only when the property is declared exactly once and the parent object is statically known. It returns `OPEN` when the parent admits unknown properties, `ABSENT` when the property is known not to exist, `AMBIGUOUS` when `oneOf`/`anyOf`/`allOf` branches declare it with incompatible schemas, and `UNSUPPORTED` when the keyword set prevents a proof. No case is guessed.
- An inline object is represented by `SchemaLocation(root=<output ref>, pointer="/properties/header")`; it is never assigned a synthetic canonical `SchemaRef`. This is the rule that prevents inventing Schema identities for nested fields.
- `validate(location, value)` validates the value against the resolved subschema using the same validator and dialect as the root. The root registry entry and the resolved sub-location both contribute to the error path.
- A `SchemaLocation` is immutable, hashable and part of every diagnostic; two locations are equal iff `(root, pointer)` are equal. `.pyi` tooling consumes the location's resolved schema (Section 6.7).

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
    private_artifact_slots: tuple[str, ...] = ()   # Host-side only; never author arguments
~~~

Rules:

- `effect` MUST agree with `Capability.mutation`: `READ` iff `mutation is False`, `MUTATION` iff `mutation is True`.
- `input_schema` and `output_schema` are exact canonical refs. They are not optional.
- `evidence_guarantees` lists the Host guarantees the Capability may produce. A Predicate Evidence slot naming a guarantee not listed here is a binding error.
- `receipt_required` is true for MUTATION and false for READ. A MUTATION with no verified Receipt/Commit Proof after possible dispatch is handled by the kernel, not silently accepted.
- `mutation_key_fields` is present for Owner MUTATION bindings according to the Owner contract; Runtime does not invent it.
- `private_artifact_slots` names Host-private material slots (for example `n1_sm`) that the Host injects on its side. The names are advisory metadata for the Host binding and are never added to `ctx.use` arguments, the request, the `CallRecord.arguments_digest` or any Skill-visible object (Section 13.11).
- `ctx.use` derives READ versus MUTATION from this binding; the author never chooses a stage keyword.
- `output_schema` MUST have an object root (`type: object` or an equivalent object-only composition). A scalar or array root is `CAPABILITY_OUTPUT_SCHEMA_INVALID` at contract build; v0.1 business output is a set of declared object properties.

### 7.5 Request Schema and contract identity

- `NodeSkillContract.request_schema` is an exact `SchemaRef` located through `SchemaResolver.resolve`, then validated. The Invocation request MUST be a JSON-object-compatible mapping. It is validated against that root location. A dataclass instance is not accepted in Node mode; the Host adapter converts trusted typed ingress into a mapping before binding, or rejects the binding.
- `contract_id` is the SHA-256 over: event type, request SchemaRef + digest, `SkillBindings.digest()`, Predicate registry snapshot digest, goal PredicateRefs, `max_actions`, and SchemaRegistry digest. `SkillBindings.digest()` already covers every CapabilityBinding, alias, PredicateBinding, Predicate contract digest and evaluator identity, so a Capability or Predicate change cannot keep the same `contract_id`.
- `ValidatedSkillModule.module_id` adds `grammar_version`, `interpreter_tag`, `skill_id` and the source digest. Any change to source, contract, registry, binding set, grammar or interpreter identity changes the module identity.
- `RegisteredSkill` records both digests. `run_nodes` re-derives them and rejects a mismatch. There is no "close enough" version match.

### 7.6 Fixture-local Schemas and Predicate binding Schemas

A fixture may add `FIXTURE`-origin Schemas, for example:

- the MAS Create request Schema;
- the SC-context projection Schema that refines the Provider's generic `context` object;
- the three Predicate bindings Schemas.

Rules:

- `FIXTURE` `schema_id` values MUST start with `urn:ca-runtime-next:fixture:`. A fixture Schema cannot claim an Owner/Provider canonical URI.
- A refinement Schema MUST declare, in its own metadata block, the canonical SchemaRef it refines, the exact digest of that base, and the base location when it refines a nested object. The resolver checks that the base resolves and the digest matches.
- A refinement MUST satisfy Section 7.8. It cannot remove a required property, change a property type incompatibly, relax a `const`/`enum`, widen a numeric/string/array bound, or increase `additionalProperties`.
- A Predicate `bindings_schema` is itself a `SchemaRef`. It may reference canonical Schemas, `SchemaLocation`-typed nested objects and refinement Schemas. It MUST type every property that the evaluator consumes; a binding property whose value is an open object cannot be used for business PASS logic unless refined.
- Predicate Evidence slot `value_schema` is the exact output Schema of the producing Capability, or a narrower refinement of it with the base digest recorded, and it is the **runtime validation target** for the slot value. `binding_type`, when present, is a **typing-only** refinement of `value_schema` used by `.pyi` only where the refined guard is statically proven; it is never a runtime acceptance gate, never constrains the evaluator's input typing (the evaluator is typed by `value_schema`), and cannot turn a valid raw value into an invalid binding.
- Fixture Schemas, Predicate registries and Provider Host bindings are implementation artifacts. They MUST be materialized in the repository and hash-locked in the fixture lock before any acceptance is claimed; this design revision pins their IDs and semantics, not their final file blobs.

### 7.7 Validation order

For one `ctx.use(parent)` call:

1. The validator has already resolved `C.NAME` to the canonical `CapabilityBinding`.
2. The kernel re-checks that the binding's `Capability` is the same object declared in the contract and installed by the Host.
3. The kernel validates supplied keyword arguments against `input_schema` before dispatch. Missing required, extra, wrongly typed, unresolved `$ref` or unusable values fail closed and do not reach the Host.
4. The Host independently validates authorization, scope and arguments against its authoritative contract. Host may materialize Schema defaults, resolve its private artifact slot and derive the mutation key.
5. The Host validates the Provider/Owner result against `output_schema` before returning it.
6. The kernel performs a defensive result-Schema check before exposing `UseResult.output`. If the Host returned a value that violates the exact output Schema, the Run is `UNRESOLVED` with `HOST_OUTPUT_INVALID`; for a MUTATION the verified MutationRecord/Receipt is preserved and no business output is exposed.
7. Static field accesses in source were already validated at step 1 against `SchemaLocation`s derived from the same root; runtime re-checks that any exposed field was declared.

### 7.8 Schema refinement relation (P2-02)

A fixture Schema is accepted only when it is provably a **refinement** (a narrower set of valid instances) of its declared base. The checker returns one of `PROVEN`, `REJECTED` or `UNPROVABLE`; only `PROVEN` is accepted. `REJECTED` and `UNPROVABLE` both fail binding with `SCHEMA_REFINEMENT_REJECTED` / `SCHEMA_REFINEMENT_UNPROVABLE`. The checker never falls back to "try it and see" and never ignores a keyword it does not understand.

| Keyword | Allowed refinement | Rejected / unprovable |
|---|---|---|
| `type` | fixture type set ⊆ base type set; `integer` ⊆ `number` | adding a type, switching to an unrelated type |
| `enum` / `const` | fixture enum ⊆ base enum; identical or narrower `const` | adding a value; different `const` |
| `required` | fixture required ⊇ base required | removing a required property |
| `properties` | each base property refined recursively; a new property is allowed only when the base admits additional property names **and** the base `additionalProperties` rule below permits that property's Schema | changing a base property incompatibly; adding a property that the base forbids |
| `additionalProperties` | `false` refines `true` or a schema; a schema refines `true` | `true` where base has `false`; a schema that does not refine the base schema |
| `minimum` / `maximum` / `exclusiveMinimum` / `exclusiveMaximum` | fixture interval ⊆ base interval | widening any bound |
| `multipleOf` | base `multipleOf` divides fixture `multipleOf` | any other change |
| `minLength` / `maxLength` | `minLength` increased, `maxLength` decreased | widening |
| `pattern` | byte-identical pattern only | any pattern change (regex containment is not decided) |
| `items` / `prefixItems` | item schemas refined recursively; tuple arity preserved | removing a tuple position; widening item schemas |
| `minItems` / `maxItems` / `uniqueItems` | `minItems` increased, `maxItems` decreased, `uniqueItems` false→true | widening |
| `oneOf` / `anyOf` / `allOf` | byte-identical keyword value | any structural change (a sub-union proof is out of scope) |
| `not`, `if`/`then`/`else`, `dependentSchemas`, `dependentRequired`, `propertyNames`, `contains` | byte-identical keyword value | any change |
| `format` | annotation only; ignored | using `format` as a refinement or assertion |
| `title`, `description`, `$comment`, `examples`, `deprecated`, `readOnly`, `writeOnly` | annotation only; ignored | (none) |
| `$id`, `$schema`, `$ref` | `$ref` may point at the declared base or a registry document; metadata may add provenance | changing `$id`/dialect; a `$ref` that escapes the registry |
| any other keyword | none | `UNPROVABLE` |

Additional rules:

- The relation is computed over the `ResolvedSchema` pair at the declared base location and the fixture root. Nested objects are checked recursively with a visited-pair set to terminate on shared `$ref`s.
- The refinement metadata block is part of the fixture Schema and is recorded in the fixture lock: `{"x-ca-refines": {"ref": {...}, "digest": "...", "pointer": "..."}}`.
- A refinement may not change the `origin` of any canonical Schema. It adds a new `FIXTURE` entry plus a refinement declaration; it never mutates or replaces the base entry.
- Schema-valued `additionalProperties` (the cross-keyword case): when the base declares `additionalProperties` as a Schema, a new fixture property is allowed only if the property's Schema is itself a **proven refinement of that base `additionalProperties` Schema**. `additionalProperties: true` or absent allows any narrower Schema; `additionalProperties: false` rejects every new property. The refinement checker applies this rule even when the new property only matches the base through the additional-properties slot, not through `properties`.
- A fixture may not chain refinements of refinements in v0.1; a refinement declares a canonical base only.

### 7.9 JSON Schema validator, dialect and resolution boundary (P2-01)

- **Dialect:** JSON Schema 2020-12 (`https://json-schema.org/draft/2020-12/schema`). Every canonical and fixture Schema must declare it. Other drafts are rejected.
- **Implementation:** the `jsonschema` Python package, `Draft202012Validator`, pinned to `jsonschema>=4.23,<5` and its `referencing>=0.35,<1` dependency. The implementation PR adds them as a native-only optional extra (for example `[project.optional-dependencies].native`) so the default install contract of the existing YAML Runtime distribution does not change; the design PR does not change `pyproject.toml`. The pin is normative for the implementation.
- **`$ref` resolution:** `referencing.Registry` assembled from `SchemaRegistry.entries()` keyed by `canonical_uri`; retrieval is a callback that raises for every URI not in `resource_uris()`. No filesystem, HTTP, package-resource or `sys.path` resolution. `jsonschema`'s default remote retrieval is never used.
- **Behavior:** `oneOf`, `anyOf`, `allOf`, `$ref`, `$defs`, `prefixItems`, `contains`, `dependentSchemas` and the 2020-12 keyword set use the library's standard semantics; Runtime does not reimplement them. Static typing uses the narrower `SchemaLocation` walk (Section 7.3) and reports `SCHEMA_UNSUPPORTED_KEYWORD` instead of guessing.
- **`format`:** `format_checker=None`. `format` is an annotation in v0.1, not an assertion. Business format checks belong to a Predicate or the Host. A fixture may not use `format` to narrow a base.
- **Error normalization:** `ValidationResult` sorts errors by `(instance_path, keyword, message)` and exposes only `(path, keyword, message)` so diagnostics are deterministic across platforms.
- **Canonical JSON:** digests use RFC 8785 (JCS) via the `rfc8785` package, pinned to `rfc8785>=0.1.4,<0.2` in the implementation PR. The implementation must self-test against the RFC 8785 test vectors and must not use `json.dumps` defaults.
- **Determinism:** Schema documents are deep-frozen in a stable key order for digesting; registry iteration is sorted by `(schema_id, version)`.

### 7.10 Predicate implementation identity (P2-03)

- `PredicateRegistry.snapshot_digest()` is the SHA-256 of the sorted canonical entries `(predicate_id, phase, bindings_schema ref + digest, evidence slots, evaluator_identity fields)`.
- `evaluator_identity.source_sha256` is the exact source artifact digest: the distribution's recorded file digest for an installed package, or the committed file digest for a fixture module. `distribution_version` is the package version or `null` for a fixture.
- `evaluator_identity.binding_schema_digest` binds the contract to the exact binding Schema it was written against.
- A Predicate implementation change changes `snapshot_digest`, therefore `contract_id`, therefore `module_id`, therefore the `RegisteredSkill` identity. A registry whose digest no longer matches the registered skill is rejected before a Run.
- Every `PredicateContract` in the native Runtime has a mandatory `EvaluatorIdentity`; there is no synthetic/legacy identity, no nullable identity field and no exemption path.

### 7.11 Python interpreter identity and verifier pin (P2-05, P1-08)

- **Supported interpreter:** exactly **CPython 3.11**. CPython 3.10 and earlier, 3.12 and later, PyPy and every other implementation are unsupported in v0.1 and are rejected with `INTERPRETER_MISMATCH` before parsing, lowering or verification. There is no multi-minor support matrix, no provisional minor and no per-minor opcode branch in v0.1. This is enforced by the native Runtime's interpreter gate, not by changing the existing distribution's `requires-python`; native-only dependencies are added as an optional extra (Section 7.9). This design PR does not change `pyproject.toml`.
- **Why pinned:** the `ModuleImageVerifier` and `NodeCodeVerifier` (Section 4.6 Step 4) use the CPython 3.11 opcode set and instruction shape. Verifying code objects from another minor with the 3.11 table would be unsound, and maintaining several tables in v0.1 is out of scope.
- **Grammar boundary:** `GRAMMAR_VERSION = "python-native-v0.1"`. The accepted syntax is exactly Section 12.1. Lowering preserves version-native AST node fields because it rewrites a parsed tree instead of synthesizing nodes.
- **Execution artifact identity:** `interpreter_tag = f"{sys.implementation.name}-{sys.version_info.major}.{sys.version_info.minor}-{sys.implementation.cache_tag}"`; for the only supported interpreter this is exactly `cpython-3.11-cpython-311`. It is recorded in `ValidatedSkillModule`, `LoweredSkillModule`, `RegisteredSkill`, and folded into `module_id` and `exec_image_digest`. A tag other than the exact supported value is `INTERPRETER_MISMATCH`.
- **Cache/reuse:** v0.1 does not serialize, cache on disk, or persist code objects, `RegisteredSkill`, `LoweredSkillModule` or validated artifacts. Registration is process-local. Reuse across processes or Python versions is therefore impossible by construction, and no cache key or reserved cache hook is part of v0.1.

## 8. Capability invocation and per-call result binding (P1-03)

### 8.1 Call identity

Every evaluation of `ctx.use(...)` allocates exactly one `call_id` from a Run-scoped monotonic sequence starting at 1:

- the id is allocated before any refusal or dispatch decision, so even a pre-dispatch refusal is traceable;
- a refused call does not consume Host action budget (Section 10.4);
- `call_id` is stable for the Run, never reused, and independent of Node names;
- the same id is passed to `HostPort.invoke` and to `HostPort.verify_evidence`;
- every `UseResult`, `CallRecord`, MutationRecord link, Receipt and VerifiedEvidence record can be resolved to that call id.

The kernel owns the sequence. A conformance test MUST assert `1, 2, 3, ...` across a failure-then-success sequence, so a refused or failed call can never cause an id to be reused.

### 8.2 UseResult and CallRecord (P1-10)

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
    predicate_id: str           # which Predicate binding consumed it
    revision: int


@dataclass(frozen=True)
class CallRecord:
    call_id: int
    node_name: str | None
    capability: Capability
    effect: CapabilityEffect
    dispatch_state: DispatchState
    call_status: CallStatus
    # current attempt
    commit_state: CommitState | None
    mutation: MutationRecord | None
    receipt: Receipt | None
    commit_proof: CommitProof | None
    # prior mutation namespace (dedupe/reconcile only)
    prior_mutation: MutationRecord | None
    prior_commit_state: CommitState | None
    prior_receipt: Receipt | None
    prior_commit_proof: CommitProof | None
    prior_call_id: int | None
    prior_invocation_id: str | None
    # call evidence and output, stored exactly once
    evidence: tuple[EvidenceRef, ...]       # raw Host descriptors, never "verified"
    output_snapshot: Mapping[str, object] | None  # unique immutable validated output
    output_digest: str | None               # RFC 8785 SHA-256 of output_snapshot
    reason: str | None
    arguments_digest: str                   # RFC 8785 SHA-256 of the dispatched arguments


class UseResult:
    """Read-only view over exactly one kernel CallRecord."""

    __slots__ = (...)
    # exposes exactly the Section 3.2 field list; audit-only CallRecord fields
    # (node_name, output_snapshot, output_digest) are not exposed directly;
    # `output` is the read-only view over output_snapshot; no computed state
    # business fields through __getattr__ only when output is available
~~~

Rules:

- `UseResult` is an identity-bearing view, not a value-equal DTO. Two calls with equal outputs are different results with different `call_id` values. It never outlives its Run; a stored `UseResult` is not accepted by another Run.
- **Unique output snapshot.** The kernel creates `output_snapshot` exactly once, inside `dispatch()`, after the Host result has been validated against the exact output Schema. It is a deep-frozen, read-only JSON object; `output_digest` is the RFC 8785 SHA-256 of its canonical bytes. There is no second output table, no lazy re-read of the Host reply and no per-consumer copy.
- `output_snapshot` and `output_digest` are `None` unless `call_status is CallStatus.OK` and, for a MUTATION, `commit_state is CommitState.COMMITTED`. A non-OK result never exposes business output, even if the Host reply contains an output value.
- `output` on `UseResult` is a read-only view over that exact `output_snapshot`; it is not a copy. Business fields are available only through `output` and only under the static OK refinement.
- v0.1 requires every bound Capability output Schema to have an object root. A non-object root is rejected at contract build with `CAPABILITY_OUTPUT_SCHEMA_INVALID`, because the author-facing business-field model is defined over object properties. No scalar-root convenience path exists.
- **All consumers read the same snapshot.** `UseResult.output`, every business-field read, cross-Node `ctx._read_output(capture_id, path)`, and Predicate Evidence slot binding resolve `capture_id -> call_id -> CallRecord.output_snapshot`. The Run-scoped capture store maps `capture_id` to `call_id` only; it stores no output value of its own. A test asserts that mutating a returned view cannot change the snapshot and that all consumers observe identical `output_digest`.
- `evidence` is the tuple of raw Host `EvidenceRef` descriptors for this call, kept for traceability. Retaining a descriptor does not verify it; `VerifiedEvidence` is produced only by a Predicate Evidence binding (Section 8.5).
- `mutation` is the current call's `MutationRecord` only when a record was actually established for this call. It is `None` for READ, for a never-dispatched call, and for a deduplicated prior mutation.
- `prior_mutation` and the other `prior_*` fields are set only for a Host deduplication/reconcile resolution that returns a verified prior record. They are never copied into the current fields.
- `receipt` is the current call's verified Receipt (identical to `commit_proof.receipt` when a current proof exists); `prior_receipt` is the full prior Receipt.
- `reason` is a stable machine-readable diagnostic string, not a business field.
- `arguments_digest` is recorded for audit; the raw argument values are not retained beyond the call in the Run record.

### 8.3 READ versus MUTATION

| Concern | READ | MUTATION |
|---|---|---|
| Dispatch route | One `HostPort.invoke` call | One `HostPort.invoke` call |
| `commit_state` (current) | Always `None` | `COMMITTED` / `NOT_COMMITTED` / `OUTCOME_UNKNOWN` only when this call was dispatched or presumed dispatched and a current record exists; `None` otherwise |
| `prior_commit_state` | `None` | Set only for a verified dedupe/reconcile prior record |
| `receipt` / `commit_proof` (current) | Always `None` | Verified current Receipt + Commit Proof for known states; `None` for `OUTCOME_UNKNOWN` without proof |
| `MutationRecord` (current) | Never | Only when dispatch is possible and a current record exists |
| Goal revision | Advances on a successful READ | A MUTATION dispatch attempt advances the revision before Host dispatch |
| Business output | Output Schema fields from the unique snapshot | Output Schema fields only on a verified `COMMITTED` + `OK` call, from the unique snapshot |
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
- For `ProofSource.CURRENT_DISPATCH`: `receipt.invocation_id == invocation.id` and `receipt.call_id == call_id`; the proof populates `commit_proof`.
- For `ProofSource.PRIOR_MUTATION`: `receipt` belongs to a prior attempt, and either `receipt.invocation_id != invocation.id` or `receipt.call_id < call_id`. The Host must also mark `dispatched=False` for the deduplicated call. The proof populates `prior_commit_proof`; `prior_call_id = receipt.call_id` and `prior_invocation_id = receipt.invocation_id`.
- `receipt.ref`, `receipt.invocation_id`, `receipt.owner_id` and `receipt.capability_id` are non-empty strings; `receipt.call_id` is a positive `int`; Owner and Capability IDs equal the canonical binding.
- A `CommitProof` whose `commit_state` is not `COMMITTED` or `NOT_COMMITTED` is invalid.
- `CommitState.OUTCOME_UNKNOWN` never has a `CommitProof`; uncertainty is not a proof of either state.
- A malformed, missing, foreign or mismatched receipt is a protocol failure: the kernel records/keeps `OUTCOME_UNKNOWN`, blocks the Run as `UNRESOLVED`, and never guesses `NOT_COMMITTED`.

### 8.5 Evidence verification and exact counts (P1-05)

The model is **lazy verification with two distinct evidence populations**:

1. **Returned EvidenceRefs (raw).** `HostResult.evidence` is a tuple of `EvidenceRef(ref, guarantee)` descriptors supplied by the Host for the exact call. The kernel stores the tuple in `CallRecord.evidence` and never promotes it. `RunResult.calls` therefore retains every returned descriptor for audit. In the MAS Create happy path this population is **15 raw descriptors**, one per call.
2. **VerifiedEvidence (verified).** A `VerifiedEvidence(ref, guarantee, capability, call_id, predicate_id, revision)` is created only when a Predicate Evidence slot is bound at evaluation time. The kernel calls `HostPort.verify_evidence(invocation, slot.capability, call_id, ref)` for that exact call and descriptor. Only the literal boolean `True` verifies; `False`, `None`, an exception or a malformed result means `EVIDENCE_UNAVAILABLE`.
3. The verified record is stored in the `PredicateEvaluation.verified_evidence` tuple and in the corresponding `RunResult.predicate_evaluations` record. In the MAS Create happy path this population is **2 records**: the NAS Decode postcondition slot `decoded` and the Goal context postcondition slot `context`. There is no third Predicate Evidence slot, so there is no third verified record.

Rules:

- A raw descriptor is never counted as verified evidence. A test that asserts `len(VerifiedEvidence) == 15` is invalid and is replaced by two separate assertions: 15 retained raw descriptors and 2 `VerifiedEvidence`.
- The guarantee must equal the slot's declared guarantee and be listed in the producing `CapabilityBinding.evidence_guarantees`.
- A missing, stale, foreign, unverifiable or non-matching Evidence item yields `Verdict.UNKNOWN` with `EVIDENCE_UNAVAILABLE` before the evaluator runs; it never yields PASS and never becomes a known business FAIL.
- Evidence verification never dispatches a Capability and never calls Reconcile.
- **No cross-call reuse:** the kernel resolves the binding's `call_id` in its own `CallRecord` table, checks `record.capability is slot.capability`, and verifies a descriptor that is present in that record's `evidence` tuple. A descriptor from another call, another Run or another Capability fails `EVIDENCE_NOT_BOUND_TO_CALL`.
- **No cross-Run reuse:** `VerifiedEvidence` and `UseResult` are Run-local objects. A binding supplied from another Run cannot resolve its `call_id` in this kernel and is rejected. Nothing is cached between Runs.
- **No stale reuse:** freshness is a Host obligation enforced through `verify_evidence`; the Runtime re-verifies on every binding. The kernel does not memoize verification results across evaluations, Predicates or Runs. A second Predicate binding to the same call re-calls `verify_evidence` and records a second `VerifiedEvidence` with its own `predicate_id` and `revision`.
- **Goal blocking:** if the Goal Predicate's Evidence slot is unavailable, the evaluation is `UNKNOWN`, the kernel blocks `UNRESOLVED`, and the Goal gate cannot pass. There is no fallback to an earlier verified record and no PASS from a stale revision.
- The Host MAY verify additional evidence eagerly on its side; such verification is not visible to Runtime and cannot be counted as a `VerifiedEvidence`. If a future design requires per-call eager verification, it must add an explicit per-call `VerifiedEvidence` record location, failure semantics and tests; v0.1 does not.

### 8.6 Exact per-call state mapping

The following table is normative. "Current" columns describe this call; "prior" columns describe a verified deduplication/reconcile resolution and are `none` in every other row. "Blocker" is the blocker recorded by the kernel after the call; terminal mapping is in Section 10.

| Situation | dispatch_state | call_status | commit_state (current) | mutation / receipt / proof (current) | prior_* | output | blocker |
|---|---|---|---|---|---|---|---|
| Run closed / blocker already set | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | existing blocker |
| Capability not declared/installed or alias mismatch | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:UNDECLARED_CAPABILITY` |
| Invalid arguments against input Schema | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:CAPABILITY_ARGUMENT_INVALID` |
| Action budget exhausted before dispatch | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:ACTION_BUDGET_EXCEEDED` |
| Host invoke raised or returned a non-HostResult, READ | `PRESUMED_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:HOST_READ_FAILED` |
| Host invoke raised or returned a non-HostResult, MUTATION | `PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | current `MutationRecord(OUTCOME_UNKNOWN, None)`; no receipt/proof | none | none | `UNRESOLVED:HOST_DISPATCH_UNCERTAIN` |
| READ succeeds | `DISPATCHED` | `OK` | `None` | none | none | output | none; epoch advances |
| READ known pre-dispatch failure (`dispatched=False`) | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:<reason>` |
| READ post-dispatch FAILED | `DISPATCHED`/`PRESUMED_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:<reason>` |
| READ `OUTCOME_UNKNOWN` | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `None` | none | none | none | `UNRESOLVED:<reason>` |
| MUTATION denied before dispatch | `NOT_DISPATCHED` | `DENIED` | `None` | none | none | none | `SAFE_STOPPED:<reason>` |
| MUTATION known pre-dispatch failure (`dispatched=False`, no mutation proof) | `NOT_DISPATCHED` | `FAILED` | `None` | none | none | none | `FAILED:<reason>` |
| MUTATION verified COMMITTED | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OK` | `COMMITTED` | current record + current receipt + `CommitProof(CURRENT_DISPATCH)` | none | output | none; epoch advanced before dispatch |
| MUTATION verified NOT_COMMITTED | `DISPATCHED`/`PRESUMED_DISPATCHED` | `FAILED` | `NOT_COMMITTED` | current record + current receipt + `CommitProof(CURRENT_DISPATCH)` | none | none | `FAILED:<reason>` |
| MUTATION `OUTCOME_UNKNOWN` | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | current record; receipt may be present; no proof | none | none | `UNRESOLVED:<reason>` |
| MUTATION proof missing after possible dispatch | `DISPATCHED`/`PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` | current `MutationRecord(OUTCOME_UNKNOWN, None)` | none | none | `UNRESOLVED:MUTATION_PROOF_UNAVAILABLE` |
| Deduplicated prior COMMITTED (`DUPLICATE_MUTATION`) | `NOT_DISPATCHED` | `FAILED` | **`None`** | none | `prior_commit_state=COMMITTED`, `prior_mutation`, `prior_receipt`, `prior_commit_proof(PRIOR_MUTATION)`, `prior_call_id`, `prior_invocation_id` | none | `FAILED:DUPLICATE_MUTATION` |
| Deduplicated prior NOT_COMMITTED (`RETRY_REQUIRED`) | `NOT_DISPATCHED` | `FAILED` | **`None`** | none | `prior_commit_state=NOT_COMMITTED`, verified prior receipt/proof | none | `FAILED:RETRY_REQUIRED` |
| Prior pending/unknown mutation | `NOT_DISPATCHED` | `OUTCOME_UNKNOWN` | `None` | none | `prior_commit_state=OUTCOME_UNKNOWN`, prior receipt may be present, no prior proof | none | `UNRESOLVED:MUTATION_PENDING` / `MUTATION_OUTCOME_UNKNOWN` |
| Invalid Host dispatch accounting | `PRESUMED_DISPATCHED` | `OUTCOME_UNKNOWN` | `OUTCOME_UNKNOWN` (mutation) | current unknown record if no verified one | none | none | `UNRESOLVED:INVALID_HOST_DISPATCH_ACCOUNTING` |
| Host returned an output violating output Schema | as reported | `OUTCOME_UNKNOWN` | as verified | as verified | none | none | `UNRESOLVED:HOST_OUTPUT_INVALID` |

`PRESUMED_DISPATCHED` is the conservative accounting state when the Host did not prove either dispatch or non-dispatch (`HostResult.dispatched is None`). It counts as a dispatched action. `NOT_DISPATCHED` is used only when the Host explicitly marked `dispatched=False` for that call, or when the Runtime refused before calling the Host, or for a semantic pre-dispatch denial (Section 8.7).

### 8.7 DENIED, pre-dispatch FAILED and no-fabrication rules

- `DENIED` is a Host authorization/scope refusal before any requested external action is submitted. It has no current `MutationRecord`, Receipt, Commit Proof, commit state or business output. It is not `NOT_COMMITTED`.
- A `DENIED` Host result that carries `dispatched=True`, a mutation record, a prior mutation or Evidence is invalid accounting. The kernel records `OUTCOME_UNKNOWN`, blocks `UNRESOLVED` and does not expose the denial as a clean safe stop.
- A known pre-dispatch `FAILED` with `dispatched=False` and no mutation proof also has no `MutationRecord` and no commit state. It may be used as a known failure; a transport error, timeout, malformed response or missing dispatch flag is not that case.
- `NOT_COMMITTED` exists only with a current or prior verified Receipt and Commit Proof supplied by the Host. The Runtime never derives `NOT_COMMITTED` from an exception, a timeout, a missing response or Skill code.
- An `OUTCOME_UNKNOWN` mutation is uncertainty, not failure. It blocks the Run and retains any verified Receipt in the current fields. It does not authorize retry and does not imply rollback.
- A non-OK call never exposes business output fields, even if the Host included an output value in its reply.
- A never-dispatched call never appears in `ExecutionOutcome.mutations` as a current record.
- A prior mutation never appears in `ExecutionOutcome.mutations` for this Run; `ExecutionOutcome.prior_mutation` records the most recent verified prior mutation.

### 8.8 Repeated dispatch prohibition and deduplication (P2-04)

- After any blocker, every subsequent `ctx.use` returns `NOT_DISPATCHED`/`FAILED` with reason `RUN_BLOCKED`, does not call the Host, does not consume action budget and does not append a MutationRecord.
- A Node may not reach a Capability call after a terminal transfer; static analysis rejects executable source after a terminator, and the runtime runner cannot resume a returned Node.
- Host deduplication is resolved inside `HostPort.invoke` before external submission. The kernel does not submit a second identical mutation. A dedupe reply with `dispatched=False` and a valid prior Receipt is mapped as in Section 8.6; the action is refunded.
- **Revision on dedupe.** A MUTATION dispatch attempt advances the goal revision exactly once, before the Host call, and that advance is **not rolled back** when the Host later reports `dispatched=False` (dedupe or known pre-dispatch failure). Goal passes are cleared at the attempt and are not restored. A conformance test asserts a deduped mutation attempt advances the revision by one and leaves `goal_passes` empty.
- A READ that is refused or fails does not advance the revision; only a successful READ advances it.
- No automatic retry exists in Node mode. A retry requires a new, explicitly requested and re-authorized Invocation with a new linked Receipt, outside this Run.
- Tests MUST assert both cases: runtime post-blocker non-dispatch and Host dedupe of an already-known mutation produce zero additional external mutation submissions.

### 8.9 Argument and result binding checks before the UseResult exists

In order, before any `UseResult` is visible to Skill code:

1. Canonical Capability identity check against the contract and installed set.
2. Effect/`Capability.mutation` consistency check.
3. Blocked/closed state and budget check.
4. Static and pre-dispatch input Schema check.
5. `HostPort.invoke` dispatch.
6. HostResult structural validation; current Receipt/CommitProof binding verification; prior Receipt/CommitProof verification for a dedupe/reconcile reply.
7. MutationRecord, dispatch-accounting and prior-field validation.
8. For OK results, defensive output Schema validation and read-only copy.
9. CallRecord commit and `UseResult` view publication.

Failure at steps 1-4 is a Runtime refusal (no Host call). Failure at steps 6-8 is a protocol failure that blocks the Run as described in Section 8.6. A prior record that fails step 6 is `UNRESOLVED:INVALID_PRIOR_MUTATION`; it is never downgraded to a clean `FAILED`.

### 8.10 Traceability invariants

Each of the following MUST be true for every Run and is tested:

1. `UseResult.call_id` equals the `CallRecord.call_id` in `RunResult.calls`.
2. A `UseResult.mutation` is the same record appended to `ExecutionOutcome.mutations` for that call.
3. A current `commit_proof` exists only when `commit_state` is `COMMITTED` or `NOT_COMMITTED`, and its `receipt` verifies against this call id and this Invocation.
4. A `prior_commit_proof` exists only when `prior_commit_state` is `COMMITTED` or `NOT_COMMITTED`, its `source is PRIOR_MUTATION`, and its receipt identifies `prior_call_id`/`prior_invocation_id`.
5. Every `VerifiedEvidence.ref` in a Predicate record resolves to a `UseResult` whose `call_id`, `capability` and guarantee match, and whose `predicate_id`/`revision` equal the consuming evaluation.
6. A call with `dispatch_state is NOT_DISPATCHED` has no current `mutation`, `receipt`, `commit_proof`, `commit_state` or `output`. It MAY have `prior_*` values only as permitted by Section 8.6.
7. No `CallRecord` has `call_status is OK` and `commit_state is NOT_COMMITTED` for a mutation.
8. No `CallRecord` has `prior_commit_state` set without `prior_mutation` and a verified `prior_receipt`.
9. `len(RunResult.calls)` equals the number of allocated call ids, including refusals; `RunResult.calls` order is call-id order.
10. Re-running the same fixture with the same Host session creates zero additional mutation submissions.
11. Every stored `CallRecord.output_snapshot` is the only business output of that call; `RunResult.calls` exposes it and no other field or store contains business output.

### 8.11 Prior-mutation semantics (the P1-03 resolution)

The split is not cosmetic; it answers the six required questions directly:

1. **No current mutation without dispatch.** A current `MutationRecord` requires `dispatch_state is DISPATCHED` or `PRESUMED_DISPATCHED`. A pre-dispatch refusal, denial or dedupe never fabricates one.
2. **History is queryable and verifiable.** A dedupe/reconcile reply exposes `prior_mutation`, `prior_commit_state`, `prior_receipt`, `prior_commit_proof`, `prior_call_id` and `prior_invocation_id`. The proof is kernel-verified with `ProofSource.PRIOR_MUTATION`; the raw Host object is not trusted.
3. **Historical COMMITTED is not a new effect.** `commit_state` stays `None`; `call_status` reflects the dedupe resolution (normally `FAILED` with `DUPLICATE_MUTATION`); no business output is exposed.
4. **Historical NOT_COMMITTED is not a retry license.** The Run blocks `FAILED` with `RETRY_REQUIRED`; no automatic retry exists. A retry needs a new Invocation with a linked Receipt, outside this Run.
5. **OUTCOME_UNKNOWN stays UNKNOWN.** A prior pending/unknown record yields `prior_commit_state=OUTCOME_UNKNOWN` and `call_status=OUTCOME_UNKNOWN`, with no proof and no `NOT_COMMITTED`.
6. **Every state resolves to a call and a Receipt.** Current states resolve through `call_id` + `commit_proof.receipt`; prior states resolve through `prior_call_id` + `prior_receipt` + `prior_commit_proof`; `VerifiedEvidence` carries its own `call_id`.

## 9. Python-native execution kernel

### 9.1 Decision: one native kernel, no adapters

The Python-native Runtime has exactly one execution-state kernel and one Predicate engine. They live in the new `ca_runtime_native` package and are used by the Node Runtime only. There is no second execution path, no adapter and no compatibility mode.

~~~text
ca_runtime_native/
  __init__.py        public authoring API: node, status enums, run_nodes, contract builders, errors
  model.py           native public value types: Capability, Subject, Invocation, Receipt,
                     MutationRecord, EvidenceRef, HostResult, ExecutionOutcome, RunResult, enums
  host.py            HostPort protocol used by the native Runtime
  authoring.py       SkillSource, parse/validate/lower/register, NodeSkillContract, SkillBindings
  schema.py          SchemaRegistry, SchemaResolver, SchemaLocation, refinement checker
  _predicate.py      PredicateEngine (private): binding validation, evaluator invocation, mapping
  _kernel.py         ExecutionKernel (private): call dispatch, mutation/proof/evidence, goal revision,
                     action budget, blocker, Goal gate, terminal outcome
  nodes.py           NodeExecutionContext + run_nodes (the only author-facing execution adapter)
~~~

Rules:

- `ca_runtime_native` imports nothing from `ca_runtime`. The existing YAML Runtime, its `run_procedure`, `SkillContract`, `Check`, `CallResult`, tests and public API are not modified, not wrapped and not used as a regression gate for the native Runtime.
- `ExecutionKernel` and `PredicateEngine` are private to the native Runtime. `NodeExecutionContext` is the only author-facing execution adapter and is thin: it translates author-facing names and views into kernel operations, and it must not reimplement `_block`, `_advance`, `_record_mutation`, `_valid_prior_mutation`, `_verify_ref`, `_goal_failure_reason` or `_finish`.
- There is no "legacy adapter", no `CallPlan` with nullable Schema fields, no `observation_mode` flag, no `failure_routes` mapping, no `on_fail`/`on_unknown` route and no `CallResult` translation. Those mechanisms existed only for the previous co-existence design and are removed.
- `HostPort` is the native Runtime's own protocol (`docs/architecture.md` Section 3 records the Host boundary): `invoke(invocation, capability, call_id, arguments) -> HostResult` and `verify_evidence(invocation, capability, call_id, evidence) -> bool`. Host ownership of authorization, dispatch accounting, Owner proof, Receipt and Reconcile is unchanged in substance.

#### 9.1.1 Native model types and Host protocol

~~~python
class Verdict(StrEnum): ...
class CallStatus(StrEnum): ...
class CommitState(StrEnum): ...
class RunStatus(StrEnum): ...


@dataclass(frozen=True, eq=False)
class Capability:
    owner_id: str
    capability_id: str
    callable_id: str
    mutation: bool


@dataclass(frozen=True)
class Subject:
    ref: str


@dataclass(frozen=True)
class Invocation:
    id: str
    event_type: str
    request: object
    subject: Subject
    action_budget: int


@dataclass(frozen=True)
class Receipt:
    ref: str
    invocation_id: str
    call_id: int
    owner_id: str
    capability_id: str
    retry_of_receipt_ref: str | None = None


@dataclass(frozen=True)
class MutationRecord:
    state: CommitState
    receipt: Receipt | None


@dataclass(frozen=True)
class EvidenceRef:
    ref: str
    guarantee: str


@dataclass(frozen=True)
class HostResult:
    status: CallStatus
    output: object = None
    evidence: tuple[EvidenceRef, ...] = ()
    mutation: MutationRecord | None = None
    prior_mutation: MutationRecord | None = None
    reason: str | None = None
    dispatched: bool | None = None


@dataclass(frozen=True)
class ExecutionOutcome:
    status: RunStatus
    reason: str | None
    mutations: tuple[MutationRecord, ...]
    prior_mutation: MutationRecord | None = None


@dataclass(frozen=True)
class NodeRecord:
    index: int
    parent_index: int | None
    name: str
    status: str


class HostPort(Protocol):
    def invoke(
        self,
        invocation: Invocation,
        capability: Capability,
        call_id: int,
        arguments: Mapping[str, object],
    ) -> HostResult: ...
    def verify_evidence(
        self,
        invocation: Invocation,
        capability: Capability,
        call_id: int,
        evidence: EvidenceRef,
    ) -> bool: ...
~~~

Rules:

- These types are the native Runtime's own model (`ca_runtime_native.model`, `ca_runtime_native.host`). They are not imported from, aliased to or adapted from `ca_runtime.model`; the enum names and values are the shared Host-facing vocabulary only.
- `Capability` is an identity object: a contract contains each exact object at most once, and `CapabilityBinding.capability` is that exact object. `(capability_id, callable_id)` is unique.
- `Receipt` binding: `receipt.owner_id == capability.owner_id`, `receipt.capability_id == capability.capability_id`, `receipt.call_id` and `receipt.invocation_id` match the exact call (Section 8.4). `retry_of_receipt_ref` is Host metadata used only by the Host's retry flow.
- `HostResult.evidence` is raw. A `VerifiedEvidence` is produced only by `HostPort.verify_evidence`, never by `HostResult`.
- `HostResult.dispatched` is tri-state: `True` (Host attests dispatch), `False` (Host proves no requested action was dispatched), `None` (conservative: counted as dispatched).
- `ExecutionOutcome.mutations` retains current-run records only; `ExecutionOutcome.prior_mutation` is the most recent verified prior record.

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
    goal_predicates: tuple[PredicateRef, ...]

    # mutable per-Run state (read-only accessors)
    actions_used: int
    call_sequence: int                 # last allocated call id; next is call_sequence + 1
    revision: int                      # goal revision
    blocker: Blocker | None
    closed: bool
    calls: tuple[CallRecord, ...]      # all allocated calls, including refusals
    mutations: tuple[MutationRecord, ...]
    prior_mutation: MutationRecord | None
    predicate_evaluations: tuple[PredicateEvaluation, ...]
    nodes: tuple[NodeRecord, ...]
    had_goal_pass: bool
    goal_passes: frozenset[PredicateRef]
~~~

State invariants:

- `revision` starts at 0. A MUTATION dispatch attempt increments it before Host dispatch and clears `goal_passes`; the advance is **not** rolled back by a later `dispatched=False` (dedupe or known pre-dispatch failure). A successful READ increments it after the call and clears `goal_passes`; a failed READ does not advance the revision.
- `goal_passes` contains only PredicateRefs that returned PASS in the current revision. A PASS from an earlier revision is stale and cannot satisfy the Goal gate.
- `blocker` is monotonic; it is never cleared. Priority is fixed in Section 10.1.
- `mutations` retains every current MutationRecord created in the Run, including `OUTCOME_UNKNOWN`; it never retains a record for a never-dispatched call and never a prior record.
- `prior_mutation` retains the most recent verified prior mutation used for deduplication/reconcile.
- `calls` retains every allocated `CallRecord`, including pre-dispatch refusals, in call-id order.
- `predicate_evaluations` retains every `PredicateEvaluation`, including invalid-binding, invalid-result and exception records.
- `nodes` retains every executed Node record; only the Node runner creates them through `begin_node`/`end_node`.
- `closed` becomes true only in `finish()`; calls and predicate evaluations after close are refused.

### 9.3 Kernel operations

~~~python
@dataclass(frozen=True)
class EvidenceBinding:
    """One Predicate Evidence slot bound to one exact call."""
    name: str
    call_id: int
    capability: Capability
    guarantee: str


@dataclass(frozen=True)
class PredicateEvaluation:
    predicate_id: str
    phase: PredicatePhase
    node_name: str | None
    verdict: Verdict | None       # None only for an invalid binding/result record
    reason: str | None
    verified_evidence: tuple[VerifiedEvidence, ...]
    revision: int
    goal_recorded: bool
    source: str                   # EVALUATOR | CHECK_EXCEPTION | INVALID_BINDING | INVALID_RESULT | RUN_BLOCKED


class PredicateEngine:
    """Private evaluator wrapper for the native Runtime."""
    def __init__(self, registry: PredicateRegistry) -> None: ...
    def resolve(self, ref: PredicateRef) -> PredicateContract: ...
    def validate_bindings(
        self,
        contract: PredicateContract,
        arguments: Mapping[str, object],
    ) -> ValidationResult: ...
    def invoke(
        self,
        contract: PredicateContract,
        arguments: Mapping[str, object],
    ) -> Verdict: ...


class ExecutionKernel:
    def begin_node(self, name: str, parent_index: int | None) -> NodeRecord: ...
    def end_node(self, record: NodeRecord, status: str) -> None: ...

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
        evidence: EvidenceRef,
        *,
        predicate_id: str,
    ) -> VerifiedEvidence | None: ...

    def evaluate_predicate(
        self,
        contract: PredicateContract,
        *,
        arguments: Mapping[str, object],
        evidence: tuple[EvidenceBinding, ...] = (),
        node_name: str | None = None,
    ) -> PredicateEvaluation: ...

    def apply_predicate_evaluation(
        self,
        evaluation: PredicateEvaluation,
        *,
        goal: bool,
    ) -> Verdict | None: ...

    def call_record(self, call_id: int) -> CallRecord | None: ...

    def block(
        self,
        status: RunStatus,
        reason: str,
        *,
        cause_call_id: int | None = None,
        node_name: str | None = None,
    ) -> None: ...

    def goal_failure_reason(self) -> str | None: ...

    def succeed(self) -> _NodeTerminal: ...
    def fail(self, reason: str) -> _NodeTerminal: ...
    def unknown(self, reason: str) -> _NodeTerminal: ...
    def stop(self) -> _NodeTerminal: ...

    def finish(
        self,
        terminal: _NodeTerminal | None = None,
    ) -> RunResult: ...
~~~

Contract of each operation:

- `begin_node`/`end_node` are the only Node-trace writers. The Node runner calls them; the adapter keeps no node list of its own.
- `dispatch` allocates a call id, performs all pre-dispatch checks (declared/installed Capability identity, `Capability.mutation` agreement with the binding's effect, blocked/closed state, budget, input Schema validation, output-root object check), calls `HostPort.invoke`, validates `HostResult`, verifies current Receipt/CommitProof and prior Receipt/CommitProof, creates the immutable `output_snapshot`/`output_digest` for an allowed OK result, updates action accounting and revision, creates the `CallRecord`, and sets the blocker when the outcome is non-OK. It returns a complete `CallRecord` even for a refusal. It never raises for a governance outcome; malformed internal state is a protocol failure that blocks the Run.
- `dispatch` derives the failure key from the Host result (`DENIED`, `OUTCOME_UNKNOWN`, `NOT_COMMITTED` when a current/prior record has that state, otherwise `FAILED`) and maps it directly to the blocker status. There is no per-call `failure_routes` override in v0.1; authors express routing with ordinary `if`/`elif`/`else` over `call_status`/`commit_state` (Section 5.6).
- `verify_evidence` is the only path to `VerifiedEvidence`; it resolves `call_id` in `calls`, checks the capability identity, checks that `evidence` is a member of that call's `evidence` tuple, calls `HostPort.verify_evidence` with the exact invocation, capability, call id and descriptor, and treats anything other than `True` as unverified. It records `predicate_id` on success.
- `evaluate_predicate` resolves `contract.ref` through the bound registry and performs the two-stage validation of Section 3.4: (1) argument shape (declared keyword names; exactly one `UseResult` per Evidence slot with the exact Capability, OK status and guarantee); (2) resolve each `EvidenceBinding` through `verify_evidence` (any failure yields UNKNOWN/`EVIDENCE_UNAVAILABLE`), substitute the slot value with the producing call's whole immutable `output_snapshot`, validate it against `slot.value_schema`, then validate the substituted Mapping against `bindings_schema`. It invokes the trusted evaluator with exactly one immutable Mapping, maps exceptions/invalid results as in Section 11.1, and returns a `PredicateEvaluation` without mutating blocker state. On an already blocked or closed Run it does not call the evaluator: it returns a recorded evaluation with `source="RUN_BLOCKED"`, `verdict=Verdict.UNKNOWN`, reason `RUN_BLOCKED`; `apply_predicate_evaluation` neither changes the existing blocker nor records a Goal pass, and `ctx.precondition`/`ctx.postcondition` return that UNKNOWN to author code.
- `apply_predicate_evaluation` is the single state-mutating predicate step: it records the `PredicateEvaluation` in `predicate_evaluations`, sets the blocker to `FAILED` for FAIL and `FAILED` for an invalid result/binding, `UNRESOLVED` for UNKNOWN or exception, and records a Goal pass only for PASS on a Goal Predicate at the current revision. Exception: an evaluation with `source == "RUN_BLOCKED"` (the Run was already blocked/closed) is recorded but does not call `block()` and does not change the existing blocker or Goal set. It returns the verdict or `None`. There is no route parameter.
- `succeed` always issues a terminal success token; `finish` decides the final status (blocker, Goal gate, or success). `fail`/`unknown`/`stop` issue the corresponding terminal tokens using the same blocker rules.
- `finish` closes the kernel and returns `RunResult`. Terminal algorithm: a recorded blocker wins; otherwise a success terminal is evaluated against the Goal gate (`SUCCEEDED`, or `FAILED:INCOMPLETE_GOAL_CHECKS` / `FAILED:STALE_GOAL_CHECK`), a fail/unknown/stop terminal maps to its recorded blocker or `FAILED:STOP_WITHOUT_BLOCKER`, and a missing or non-token return is `FAILED:NODE_RETURNED_WITHOUT_TRANSFER` (a backstop unreachable for accepted source). `ctx.succeed()` on a blocked Run returns the blocker status instead of success.
- `call_record(call_id)` is the read-only lookup used by `UseResult`, cross-Node capture and Predicate Evidence binding. It is the only way to obtain a stored output snapshot.

`RunResult` for the native Runtime is:

~~~python
@dataclass(frozen=True)
class RunResult:
    outcome: ExecutionOutcome
    nodes: tuple[NodeRecord, ...]
    actions_used: int
    action_budget: int
    calls: tuple[CallRecord, ...] = ()
    predicate_evaluations: tuple[PredicateEvaluation, ...] = ()
    skill_module_id: str | None = None
~~~

`predicate_evaluations` is the authoritative predicate record list, including `VerifiedEvidence`. There is no legacy-compatible `checks` view: no consumer outside the native Runtime exists, and v0.1 does not reserve one.

### 9.4 Ownership matrix

| Concern | Host | ExecutionKernel | Node adapter (`NodeExecutionContext`/`run_nodes`) | Skill author |
|---|---|---|---|---|
| Call dispatch | Authorizes, validates scope/arguments, dispatches, owns dedupe/Reconcile | Allocates call id, enforces blocker/budget/declared Capability, validates input Schema, calls `HostPort.invoke`, maps result to blocker | Resolves capture id to the canonical `CapabilityBinding` and calls `dispatch` | Calls `ctx.use(C.NAME, ...)` only |
| Mutation tracking | Produces verified MutationRecord/Receipt/proof; owns durable record | Verifies binding, stores current and prior records separately, maps commit states | Exposes `commit_state`/`prior_commit_state` on `UseResult` | May inspect metadata; cannot create or alter records |
| Receipt verification | Creates Receipt; attests Owner proof | Verifies structural binding to invocation/call/owner/capability; builds `CommitProof` only after verification | No direct access | No access to HostPort; cannot forge a receipt |
| Evidence verification | Supplies raw `EvidenceRef` descriptors; verifies exact evidence | Binds a slot to one call id, verifies one descriptor, records `VerifiedEvidence` | Passes the Predicate Evidence slot binding through | May bind a `UseResult` to a Predicate; cannot supply a raw evidence map |
| Output | Returns the validated result value | Creates the unique immutable `output_snapshot` + digest; all reads resolve through `call_record` | `UseResult.output`, business fields and `_read_output` read the stored snapshot | Reads declared fields only on OK paths |
| Goal revision | No Runtime-visible role | Increments on mutation attempt and successful READ; clears Goal passes | Same kernel | No revision control |
| Action budget | Supplies positive Host budget; enforces authoritative ledger including Reconcile reads | Computes `min(Host, Skill)`, counts Skill dispatches, refunds only proven non-dispatch, refuses before dispatch | Same kernel | No budget control |
| Node trace | No role | Owns `nodes`; `begin_node`/`end_node` | Runner calls kernel trace | No trace control |
| UNKNOWN | Reports uncertain dispatch/reconcile honestly | Preserves uncertainty, sets terminal blocker, prohibits further dispatch, never fabricates failure/commit | Can route to a terminal Node; cannot clear the blocker | `ctx.unknown()` is a terminal marker only |
| Reconcile | Owns exact-operation Reconcile using original Receipt; may consume internal budget | Accepts a reconciled result in the same call reply; blocks UNRESOLVED when still unresolved | Same kernel | No Reconcile API |
| Goal Predicate | No role beyond Evidence/Owner attestations | Resolves Goal refs, records PASS by revision, enforces stale/incomplete gate | Maps `goal_predicates` to canonical refs | `ctx.succeed()` requests the gate |
| Terminal outcome | Supplies call/evidence facts | Owns blocker priority and terminal mapping; closes the Run once | Converts return tokens into kernel terminal decisions | `succeed/fail/unknown/stop` only |

### 9.5 Node adapter contract (`NodeExecutionContext` + `run_nodes`)

The Node adapter is the only place where the author-facing API meets the kernel. It is thin and performs only translation:

- Exposes `input`, `subject`, `use`, `precondition`, `postcondition`, `next`, terminal methods and the lowered private helpers (`_use`, `_precondition`, `_postcondition`, `_read_output`, `_read_input`, `_next`, `_terminal`).
- Accepts only a `RegisteredSkill`; it has no `ModuleType` path, no path/handle path and no partially validated artifact path.
- `ctx.use(binding, **arguments)` is the author-facing form lowered to `ctx._use(capture_id, **arguments)`. The adapter resolves `registered.captures[capture_id]`, verifies the table id and that the capture belongs to the active Node, calls `kernel.dispatch(capture.binding, arguments, node_name=...)`, stores `capture_id -> call_id` in the Run-scoped capture store, and returns a `UseResult` view over the returned `CallRecord`.
- `ctx._read_output(capture_id, path)` looks up `capture_id -> call_id`, calls `kernel.call_record(call_id)`, and returns the value at `path` from `record.output_snapshot`. A missing capture, a call that did not produce an OK snapshot, a path that was not statically proven, or a value that does not match the declared `SchemaLocation` is a binding/protocol failure that blocks the Run.
- The lowered `ctx._precondition(site_id, ...)` / `ctx._postcondition(site_id, ...)` forms resolve `registered.predicate_sites[site_id]`, verify the table id and that the site phase matches the called helper (`PREDICATE_PHASE_MISMATCH` otherwise), pass the author keyword arguments through unchanged to `kernel.evaluate_predicate(...)` (the kernel performs the Section 3.4 two-stage substitution and validation), then `kernel.apply_predicate_evaluation(evaluation, goal=<is that ref a Goal Predicate>)` and return the verdict. When `apply_predicate_evaluation` returns `None` (invalid result or invalid binding), the adapter returns `Verdict.UNKNOWN` to author code as required by Section 11.1; `RUN_BLOCKED` evaluations also return `Verdict.UNKNOWN`.
- Lowered `ctx._next(target_index)` returns a private `_NodeTransfer` token; lowered `ctx._terminal(code, reason)` maps `SUCCEED`/`FAIL`/`UNKNOWN`/`STOP` to the kernel's `succeed`/`fail`/`unknown`/`stop` operation and returns its private `_NodeTerminal` token. The Node runner converts these tokens into kernel terminal decisions. The token classes are returned values only and are never referenced from lowered code or bound as globals. There is no `BaseException` transfer.
- `run_nodes` performs the binding checks of Section 4.7 and then drives the Node loop of Section 5.4.
- The adapter MUST NOT keep a second output store, a second mutation list, a second blocker, a second action counter or a second Goal set. Its only Run-scoped mutable state is the `capture_id -> call_id` map, and that map holds no business value.

### 9.6 State-transition table

| Event | actions_used | revision | goal_passes | mutations | blocker |
|---|---|---|---|---|---|
| Run start | 0 | 0 | empty | empty | none |
| Pre-dispatch refusal | unchanged | unchanged | unchanged | unchanged | set by refusal reason |
| READ dispatch attempt | +1 before Host call | unchanged | unchanged | unchanged | none yet |
| READ OK | action kept | +1 after call | cleared | unchanged | none |
| READ known non-dispatch (`dispatched=False`) | refunded | unchanged | unchanged | unchanged | set per status |
| READ failure/unknown after dispatch | action kept | unchanged | unchanged | unchanged | set per status |
| MUTATION dispatch attempt | +1 before Host call | +1 before Host call | cleared | unchanged | none yet |
| MUTATION COMMITTED | action kept | as advanced | cleared | append current record | none |
| MUTATION NOT_COMMITTED | action kept | as advanced | cleared | append current record | `FAILED` |
| MUTATION OUTCOME_UNKNOWN | action kept | as advanced | cleared | append unknown current record | `UNRESOLVED` |
| MUTATION dedupe (`dispatched=False`, prior verified) | refunded | +1 (already advanced; not rolled back) | cleared | unchanged (prior record retained) | `FAILED` |
| MUTATION known pre-dispatch failure (`dispatched=False`, no prior) | refunded | +1 (already advanced; not rolled back) | cleared | unchanged | `FAILED` |
| Predicate PASS | unchanged | unchanged | add Goal ref if Goal | unchanged | none |
| Predicate FAIL | unchanged | unchanged | unchanged | unchanged | `FAILED` |
| Predicate UNKNOWN / evaluator exception | unchanged | unchanged | unchanged | unchanged | `UNRESOLVED` |
| Predicate invalid result/binding | unchanged | unchanged | unchanged | unchanged | `FAILED` |
| Predicate call on blocked/closed Run (`RUN_BLOCKED`) | unchanged | unchanged | unchanged | unchanged | unchanged (existing blocker kept) |
| Terminal success | unchanged | unchanged | unchanged | unchanged | none; outcome SUCCEEDED only if gate passes |
| Terminal fail/unknown/stop | unchanged | unchanged | unchanged | unchanged | as recorded |

The kernel MUST reject any dispatch after `closed` or after a blocker, before touching the Host or action counter.

### 9.7 Kernel conformance obligations

Implementation is not accepted until all of the following pass:

1. A kernel unit test suite drives this transition table directly with a Fake Host: every row of Section 8.6 and Section 9.6 is asserted as an exact state tuple.
2. Capture-table conformance: for every lowered `capture_id`, `ctx._use(id)` resolves exactly the binding recorded in `registered.captures[id]`; an out-of-range id, a table/id mismatch, a capture referenced from the wrong Node, or a resolved binding with a different `(capability_id, callable_id)`/output Schema fails closed with the exact diagnostic and no Host call.
3. Predicate-site conformance: for every lowered `site_id`, the helper resolves exactly `registered.predicate_sites[id]`; a phase mismatch, a predicate-id mismatch or a `contract_digest` mismatch fails before evaluation and records no verdict.
4. Output-snapshot conformance: `CallRecord.output_snapshot` is created once; `UseResult.output`, every business-field read, `_read_output` and Predicate Evidence binding observe the same `output_digest`; a non-OK call has `output_snapshot is None` and `output_digest is None`; no second output store exists (a source scan asserts no other field holds business output).
5. Evaluator-contract conformance: `PredicateEvaluator` is invoked with exactly one `Mapping`; a two-argument or keyword-only evaluator cannot be registered; a non-`Verdict` return and a raised exception produce the Section 11.1 records and blockers; no route parameter exists anywhere.
6. Image-verifier conformance: a minimal valid Skill passes `ModuleImageVerifier` + `NodeCodeVerifier`; a retained module docstring, a substituted module image, an extra global/`STORE_NAME`, a non-allowlisted opcode, a backward jump, a forbidden attribute name and a nested `CodeType` each fail with `MODULE_IMAGE_INVALID` / `NODE_IMAGE_INVALID` and no code object is registered.
7. A Fake Host that records invocations proves a blocker prevents a second dispatch and that dedupe never submits twice.
8. A dedupe-revision test proves a MUTATION dedupe advances the revision once and leaves `goal_passes` empty.
9. A prior-namespace test proves a dedupe reply fills only `prior_*` and never `commit_state`/`mutation`/`receipt`/`output`.
10. An independence scan/CI check asserts that `ca_runtime_native` imports nothing from `ca_runtime`, and that the native package contains no `CallResult`, `Legacy*`, `run_procedure`, `observation_mode`, `failure_routes`, `on_fail`/`on_unknown` or compat shim symbol.

### 9.8 Reconcile flow in the native kernel

Reconcile is Host-internal and is not a `HostPort` method exposed to the Runtime:

1. The kernel dispatches a MUTATION with the original correlation Receipt known to the Host.
2. Before returning, the Host MAY reconcile the exact operation/Receipt using its authorization and internal budget. Host-owned Reconcile READs consume the same effective action budget in the Host's authoritative ledger; they are not counted in `RunResult.actions_used`.
3. `COMMITTED` resolved before the reply: Host returns `OK` with a verified `MutationRecord(COMMITTED, Receipt)`; the kernel accepts it as the outcome of the original operation and the Run may continue.
4. `NOT_COMMITTED` resolved before the reply: Host returns `FAILED` with a verified `MutationRecord(NOT_COMMITTED, Receipt)`; the kernel blocks `FAILED`. No automatic retry is authorized.
5. Still unknown: Host returns `OUTCOME_UNKNOWN` with whatever receipt/uncertainty it can attest; the kernel blocks `UNRESOLVED` and the Run closes. Later Host reconciliation updates the Host record but does not rewrite the completed Run.
6. A retry requires a new, explicitly requested and re-authorized Invocation with `retry_of_receipt_ref` set to the original Receipt. The retry creates a new linked Receipt. That flow is outside Node-mode Runtime.
7. `ctx.unknown()` never initiates Reconcile and never authorizes a retry. It is only a terminal marker after the Host/Runtime boundary has established uncertainty.

## 10. UNKNOWN, Goal PASS and terminal outcomes

### 10.1 Blocker priority

The kernel fixes this blocker priority:

| Priority | RunStatus | Numeric rank |
|---|---|---:|
| highest override | `UNRESOLVED` | 2 |
| middle | `SAFE_STOPPED` | 1 |
| lowest | `FAILED` | 0 |

When `block()` is called again, a status with a higher rank replaces the recorded blocker; an equal or lower rank does not replace it. The recorded reason and cause call follow the winning blocker. This means a later `OUTCOME_UNKNOWN` can override an earlier known `FAILED`, but a later `FAILED` cannot hide an earlier `UNRESOLVED`. Tests must assert this behavior; no adapter or author code may redefine it.

`SUCCEEDED` is never a blocker. `finish()` issues it for a success terminal when blocker priority and the Goal gate both pass; `ctx.succeed()` only returns the success terminal token.

### 10.2 UNKNOWN semantics

- `OUTCOME_UNKNOWN` means "the Runtime cannot prove either commit or non-commit". It is a terminal Run blocker.
- After an `OUTCOME_UNKNOWN` call result or a `Verdict.UNKNOWN` Predicate, every further `ctx.use` returns `NOT_DISPATCHED`/`FAILED` with `RUN_BLOCKED`; no Host dispatch occurs. A `ctx.precondition`/`ctx.postcondition` call after a blocker does not run its evaluator: it returns `Verdict.UNKNOWN` with reason `RUN_BLOCKED`, records a `RUN_BLOCKED` evaluation, and leaves the existing blocker and Goal set unchanged (Section 9.3).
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

`ctx.succeed()` always returns the success terminal token; the kernel `finish` step returns `SUCCEEDED` only when `goal_failure_reason()` is `None`, and otherwise terminates as `FAILED` with:

- `INCOMPLETE_GOAL_CHECKS` when no Goal has ever passed and at least one is missing;
- `STALE_GOAL_CHECK` when a Goal passed earlier but was invalidated by a later revision;
- `STALE_GOAL_CHECK` when the issued success token belongs to an older revision.

An issued success token is never a protocol failure: `NODE_RETURNED_WITHOUT_TRANSFER` is reserved for a malformed lowered Node that returns `None`, which accepted source cannot produce.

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

### 10.4 Action budget

The action budget rule is fixed as follows:

- `Invocation.action_budget` MUST be a positive `int`, enforced by `HostPort` and checked by `run_nodes`; `bool` is not accepted as an `int`.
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

## 11. Predicate result and exception mapping

### 11.1 Native mapping (P1-09, P2-14)

The Runtime applies exactly this mapping to every Predicate evaluation:

| Predicate evaluator outcome | Verdict | Reason | Default blocker | Notes |
|---|---|---|---|---|
| Returns `Verdict.PASS` | `PASS` | none | none | Goal pass if a Goal ref at this revision |
| Returns `Verdict.FAIL` | `FAIL` | `CHECK_FAILED` | `FAILED` | Author routes with `if verdict is Verdict.FAIL` |
| Returns `Verdict.UNKNOWN` | `UNKNOWN` | `CHECK_UNKNOWN` | `UNRESOLVED` | Author routes with `else`/`elif` |
| Raises any exception | `UNKNOWN` | `CHECK_EXCEPTION` | `UNRESOLVED` | Never PASS, never a business FAIL; evidence already verified is retained |
| Returns `bool`, `None`, a string or any non-`Verdict` value | invalid | `INVALID_CHECK_RESULT` | `FAILED` | `PredicateEvaluation.verdict is None`, `source == "INVALID_RESULT"`; explicit protocol failure, not UNKNOWN |
| Binding input invalid (missing/extra/type/evidence shape) | invalid | `INVALID_PREDICATE_BINDING` / `EVIDENCE_UNAVAILABLE` | `FAILED` for invalid binding; `UNRESOLVED` for unavailable evidence | Evidence unavailability keeps uncertainty |
| Predicate alias/phase/registry invalid | invalid | `PREDICATE_*` binding error | `FAILED` | Static validation rejects it before execution; runtime backstop fails closed |
| Predicate call on an already blocked/closed Run | `UNKNOWN` | `RUN_BLOCKED` | unchanged existing blocker | Evaluator is not called; record has `source == "RUN_BLOCKED"`; no Goal pass recorded |

Rules:

- Author-facing return is always a `Verdict`. When the recorded evaluation has `verdict=None` (invalid result or invalid binding), `ctx.precondition`/`ctx.postcondition` return `Verdict.UNKNOWN` and the Run blocks `FAILED` as in the table; author code cannot branch on `None`. For `RUN_BLOCKED` the return is `Verdict.UNKNOWN` and the previously recorded blocker is unchanged.
- The evaluator is invoked with exactly one immutable `Mapping[str, object]`; the Runtime never calls it with a positional output or with keyword arguments. A `PredicateEvaluator` with any other signature is a registration error (`EVALUATOR_SIGNATURE_INVALID`) and cannot be bound.
- **Routes do not exist.** `on_fail`, `on_unknown` and per-call `failure_routes` are not part of v0.1. A valid FAIL always blocks `FAILED`; a valid UNKNOWN or evaluator exception always blocks `UNRESOLVED`; an invalid result/binding always blocks `FAILED`. Authors express routing by comparing the returned `Verdict` in ordinary source (`if / elif / else`) and calling `ctx.next(...)`/a terminal method.
- Therefore the invalid-return case cannot be "routed": there is no route parameter for it to bypass, and no protocol failure can be softened into a business branch. This closes the P2-14 ambiguity by removing the ambiguity's cause.
- The Node Runtime MUST NOT turn an evaluator exception into `Verdict.FAIL`, `PASS`, `NOT_COMMITTED`, or a known business result. Evidence that was already verified remains traceable in the evaluation record even when the evaluator raised.
- An invalid evaluation is recorded with `verdict=None` and a stable reason; `apply_predicate_evaluation` blocks `FAILED` and returns `None`. No Goal pass can be recorded from an invalid evaluation.

### 11.2 Evidence-unavailable versus evaluator-exception

These are different uncertainties:

- Missing, stale, foreign or unverifiable Evidence yields `Verdict.UNKNOWN` with `EVIDENCE_UNAVAILABLE` before the evaluator runs; the Run is `UNRESOLVED`.
- A verified Evidence set followed by an evaluator exception yields `Verdict.UNKNOWN` with `CHECK_EXCEPTION`; the Run is `UNRESOLVED`.
- A malformed binding shape (a raw mapping where a `UseResult` is required, a wrong Capability, a duplicate slot, a missing keyword, an extra keyword) is an author/protocol error and fails closed as `FAILED`; it is not an uncertainty.

The distinction is observable and tested. Node authors route both UNKNOWN cases to the same unresolved terminal Node in v0.1; the reason codes differ for diagnostics.

### 11.3 No coercion after a blocker

Once a Predicate sets a blocker, a later Predicate or terminal call cannot clear it. A later PASS does not make the Run successful; a later FAILED cannot override an earlier UNRESOLVED because of the blocker priority. The only continuation is a terminal Node.

## 12. AST v0.1 grammar: allow and deny

### 12.1 Closed allowlist

The validator uses a closed allowlist. Any AST node not listed below is rejected with a source-located diagnostic before the Skill is invoked.

| Area | Allowed in v0.1 | Rejected in v0.1 |
|---|---|---|
| Module | Optional module docstring (stripped at lowering); exact approved imports; top-level `@node` functions | Executable module statements, classes, nested definitions, dynamic registration, module constants |
| Imports | `from ca_runtime_native import node, CallStatus, CommitState, Verdict`; `from contract import C, P` | All other modules, wildcard imports, aliases, relative imports, function-local imports, `__import__` |
| Functions | Top-level `@node`; exactly one positional `ctx` parameter; no annotations and no defaults | Other decorators, stacked decorators, decorator arguments, annotations, defaults, `*args`, `**kwargs`, positional-only, nested functions, lambdas, async |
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
- An optional module docstring is accepted only as the first module statement; lowering strips it (Section 4.6 Step 2), so it can neither execute nor affect the compiled module image.
- Node-authored `return` is rejected; internal returns exist only in lowered code.
- Any attempt to intercept transfer with exception handling or a context manager is rejected before execution.
- String literals may be used as constants, reason codes and Schema values; string formatting and concatenation are not expression forms. A reason argument must be a string literal or a previously bound string value.

### 12.3 Structural bounds versus execution bounds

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

## 13. MAS Create Fake Host acceptance fixture

### 13.1 Boundary and artifact pins

The fixture is a deterministic authoring/Runtime acceptance case. It does not import or execute the current YAML E2E, modify ca-skills #105, call live MAS HTTP endpoints, or claim real 5GC integration. All Owner and Provider behavior is simulated by a Fake Host that implements the real `HostPort` and is driven through the real parser, validator, lowerer, register step and kernel.

| Source | Immutable identity | Use and qualification |
|---|---|---|
| Owner MAS contract package | `env-openamsm` tag `owner-mas-1.6.0`; source commit `989e064cc02d4851d1e334a226bbcfd37524d5a3`; publication digest `sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b`; ZIP SHA256 `a4d5272b8a71ca673293eb837834d588465cb5b6a7e8279da5f4f2a68a99d027`; `capability-contracts.yaml` Git blob `0eed9565c0de77f2b99bac1ff2940c7a72aa43a6`; `evidence-guarantees.yaml` within the same package | Published Owner 1.6.0 package; 22 public Capability/Callable pairs; exact source for the 13 Owner Capability/Callable mappings, output fields and Evidence guarantees |
| Provider catalog snapshot | `ca-client-tools` commit `5ba1f490b2364f0216937b9ab78cc8b0400f506f`; `contracts/provider-bindings/v3/provider-bindings.yaml`, Git blob `59ec5aa56fd1623008f566912e40296460efe55e` | Pinned source snapshot of Provider catalog v3. Candidate/private catalog; not a claim that Provider 3.0.0 was released |
| NAS Decode output Schema | Same Provider commit; `contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json`, Git blob `743c09ca12f4bb6c5024f205fd0f1b266aab914a`; `$id` `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3` | Exact typed Decode output consumed by the fixture |
| NAS Decode query Schema | Same Provider commit; `contracts/provider-bindings/v3/schemas/codec-nas-5gsm-decode-query.schema.yaml`, `$id` `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-query:v3` | Intentionally empty; raw N1 material stays in the Host private artifact slot |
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
| Provider NAS Decode fixture Capability binding | alias `PROTOCOL_NAS_5GSM_DECODE`; owner/provider `ca-client-tools.sbi`; capability `protocol.nas.5gsm.decode`; Callable `ca-client-tools.codec.nas.5gsm.decode`; effect READ; input query Schema `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-query:v3`; output `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3`; Host guarantee `nas.5gsm.decode-qualified`; `private_artifact_slots=("n1_sm",)` (fixture-local alias of the pinned catalog slot `n1Message`, whose private argument pointer is `/n1_sm`) |
| Provider MAS Context READ fixture Capability binding | alias `MAS_CONTEXT_READ`; owner/provider `ca-client-tools.sbi`; capability `openamsm.smf.mas.context.read`; Callable `ca-client-tools.openamsm.smf.mas.context.read`; effect READ; input `urn:wtlab:ca-client-tools:openamsm:mas-context-read-query:v1`; output `urn:wtlab:ca-client-tools:openamsm:mas-context-result:v1`; Host guarantee `mas.context-read` |
| Owner Capability bindings | 13 aliases `MAS_*` mapped to the exact Owner 1.6.0 Capability objects in Section 13.4 order; each input/output SchemaRef from Section 13.1; effect MUTATION; `receipt_required=True`; Evidence guarantee from Section 13.4 |
| Fixture request Schema | `urn:ca-runtime-next:fixture:mas-create-request:v1`; object with `additionalProperties: false`; required `supi` (string, `^imsi-[0-9]{1,15}$`), `pduSessionId` (integer 1..15), `dnn` (string), `sNssai` (object `sst` integer, optional `sd` 6-char string), `pduSessionType` (const `IPV4`) |
| SC-context projection Schema | `urn:ca-runtime-next:fixture:mas-sc-context-projection:v1`; refines `urn:wtlab:ca-client-tools:openamsm:mas-context-result:v1` by requiring `masId: SC`, `status: AVAILABLE`, `context.lifecycle: ESTABLISHED`; records the base Schema digest and the `SchemaLocation` of `context`; does not relax the Provider Schema |
| Request-admitted Predicate bindings Schema | `urn:ca-runtime-next:fixture:mas-create-request-admitted-bindings:v1`; property `request` references the fixture request Schema |
| NAS-qualified Predicate bindings Schema | `urn:ca-runtime-next:fixture:nas-5gsm-create-request-qualified-bindings:v1`; properties `request` (fixture request Schema) and `decoded` (NAS Decode output Schema); Evidence slot `decoded` |
| SM-context-established Predicate bindings Schema | `urn:ca-runtime-next:fixture:mas-sm-context-established-bindings:v1`; property `context` references the Provider MAS Context result Schema (the slot's `value_schema`), so a non-established value is still a valid raw input and the evaluator decides FAIL/UNKNOWN; the SC-context projection is recorded only as a typing-only `.pyi` refinement where the ESTABLISHED guard is proven; the evaluator input is typed by `value_schema` and must handle non-established values |
| Predicate registry identity | `tests/fixtures/mas_create/predicates.py` and its source SHA-256; three `EvaluatorIdentity` records with `package="mas-create-fixture"`, `module="predicates"`, exact qualnames, `distribution_version=None`, `source_sha256=<file digest>`, `binding_schema_digest=<bindings Schema digest>`. The registry snapshot digest is recorded in the fixture lock and folded into `contract_id`. |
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
build_node_skill_contract(
    event_type="pdu_session.create",
    request_schema=SchemaRef("urn:ca-runtime-next:fixture:mas-create-request:v1", "1"),
    bindings=SkillBindings(...15 CapabilityBinding + 3 PredicateBinding entries...),
    predicate_registry=FixturePredicateRegistry(...3 fixture Predicates...),
    goal_predicates=(PredicateRef("test.mas.sm-context.established"),),
    max_actions=16,
    schema_registry=(...pinned Owner/Provider + fixture Schemas...),
)
# contract_id is computed by build_node_skill_contract and recorded by the fixture lock.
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
- For every call, it returns exactly one raw `EvidenceRef(ref=f"evidence-{n}", guarantee=<Section 13.4 guarantee>)` and `dispatched=True`. These are 15 raw descriptors, not 15 verified records.
- `verify_evidence(invocation, capability, call_id, evidence)` returns exactly `True` iff `evidence.ref == f"evidence-{call_id}"` and the guarantee equals the producing Capability's guarantee; otherwise `False`. The kernel calls it only for the two bound Predicate Evidence slots (Section 8.5).
- No real network, Owner/Provider process or 5GC behavior is involved.

### 13.7 Expected RunResult assertions

The happy path MUST assert all of:

- `outcome.status is RunStatus.SUCCEEDED`;
- exactly the 16 Node names and order in Section 13.4, and 16 `NodeRecord`s;
- exactly the 15 call ids `1..15`, Capability IDs and Callable IDs in dispatch order;
- exactly 15 `CallRecord`s; `dispatch_state is DISPATCHED` for all;
- 13 MUTATION call records with `call_status is OK`, `commit_state is COMMITTED`, `mutation` and current `receipt` present, `commit_proof.source is CURRENT_DISPATCH`, and the Receipt matching call id/Owner/Capability;
- 2 READ call records with `commit_state is None`, no mutation, no receipt, no commit proof;
- no call record with any `prior_*` field populated on the happy path;
- 13 entries in `outcome.mutations`, each COMMITTED and each identical to the corresponding call's `mutation`;
- **15 raw `EvidenceRef` descriptors** retained across `RunResult.calls` (the sum of `len(record.evidence)`), each with the exact `evidence-{n}` ref and the Section 13.4 guarantee;
- **exactly 2 `VerifiedEvidence` records**, both in `RunResult.predicate_evaluations`: one in the `P.NAS_5GSM_CREATE_REQUEST_QUALIFIED` evaluation (slot `decoded`, call 1, `predicate_id="test.mas.nas-5gsm.create-request-qualified"`) and one in the Goal `P.MAS_SM_CONTEXT_ESTABLISHED` evaluation (slot `context`, call 15, `predicate_id="test.mas.sm-context.established"`); each resolves to the matching call id and guarantee;
- the final Goal Predicate evaluated PASS in the last revision;
- `actions_used == 15`, `action_budget == 16`, `len(HostInvocationLog) == 15`, no Host-internal Reconcile read;
- the exact argument maps of Section 13.5, compared as canonical JSON (RFC 8785);
- the exact outputs of Section 13.6 and the exact downstream projections in Section 13.5;
- no `UseResult` with `NOT_DISPATCHED` and a current mutation field, and no `OK + NOT_COMMITTED` combination;
- no Skill-visible argument, request, `CallRecord.arguments_digest` input or log line contains the Host-private N1 bytes (Section 13.11);
- every `CallRecord.output_snapshot` digest is stable across two identical Runs and all consumers (`UseResult.output`, business fields, `_read_output`, Predicate Evidence) report the same digest;
- `skill_module_id` equals the recorded source+contract+registry identity.

### 13.8 N1 Decode consumption and Predicate verdicts

The Provider's family-level NAS 5GSM Decode READ receives raw N1 through the Host private material/artifact slot. The Skill does not pass raw N1 as an argument; the query Schema is intentionally empty and the private `n1_sm` material is Host-supplied.

**PDU Session Type mapping basis (P2-12).** The request uses the fixture enum value `IPV4`; the pinned Decode output Schema types `projection.pduSessionType` as an integer without an enum. The relationship between the two is a business invariant of the fixture Predicate, not something the JSON Schema proves. The mapping is fixed as follows, using 3GPP TS 24.501 (5GSM PDU session type value): value `1` = IPv4, `2` = IPv6, `3` = IPv4v6, `4` = Ethernet, `5` = Unstructured. The fixture's `P.NAS_5GSM_CREATE_REQUEST_QUALIFIED` evaluator therefore maps the request value `IPV4` to the expected decoded integer `1` and declares that mapping explicitly in its source and in the fixture lock. This is a fixture Predicate invariant; it does not claim the Provider Schema encodes it.

The Decode Predicate consumes all of the following from the pinned Decode output before the first Owner mutation:

- `protocol == "NAS_5GSM"`;
- business `status == "SUCCESS"`;
- `messageType == "PDU_SESSION_ESTABLISHMENT_REQUEST"` and `messageTypeCode == 193` (`0xC1`);
- `lifecycle == "CREATE"`;
- `direction == "UE_TO_NETWORK"`;
- `rawLength > 0`;
- `header.extendedProtocolDiscriminator == 46` (`0x2E`);
- `header.pduSessionIdentity == invocation.request["pduSessionId"]` (10);
- `qualification.complete`, `qualified`, `rawPreserved`, `structuralParse`, `projectionValid`, `reencodeEligible`, `reencodeVerified` are all `true`;
- `qualification.extensionRisk is false`;
- `qualification.consumedBits == qualification.totalBits`;
- `qualification.ieToDo == []`;
- `projection.pduSessionType == 1` (IPv4 under the TS 24.501 mapping above; the fixture Predicate compares against its declared mapping of the request enum, not against a value implied by the Provider Schema).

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
| 8 | Deduplicated prior COMMITTED | call 3 returns `FAILED`, `reason="DUPLICATE_MUTATION"`, `prior_mutation=COMMITTED`, `dispatched=False`, no current mutation | `FAILED`; `UseResult.commit_state is None`, `UseResult.prior_commit_state is COMMITTED`, `prior_commit_proof.source=PRIOR_MUTATION`, `prior_call_id`/`prior_invocation_id` set, no current `mutation`, no `mutation` field populated, no output; no new current mutation record; no call 4; action refunded; revision advanced by the attempt and not rolled back |
| 9 | Reconcile remains UNKNOWN | call 3 returns `OUTCOME_UNKNOWN` after an internal Reconcile READ | `UNRESOLVED`; one internal Reconcile read recorded by Host; no later mutation; completed Run is not rewritten later |
| 10 | Final Goal predicate FAIL | call 15 context output says `lifecycle="RELEASED"` (valid against the Provider result `value_schema`; the ESTABLISHED projection is typing-only); Predicate FAIL | `FAILED`; 13 committed mutations retained; no `SUCCEEDED`; the binding is valid, so this is a Predicate FAIL and not `INVALID_PREDICATE_BINDING` |
| 11 | Final Goal predicate UNKNOWN | call 15 output lacks typed `context.lifecycle` (raw output still valid against `value_schema`) or Evidence unavailable | `UNRESOLVED`; no `SUCCEEDED`; the evaluator returns UNKNOWN and the binding is valid |
| 12 | READ business `UNAVAILABLE` | call 15 returns `status="UNAVAILABLE"` with `CallStatus.OK` | Call status stays OK; the Goal Predicate returns FAIL for a verified non-established state; no call-status rewrite; Run `FAILED` |
| 13 | Goal PASS becomes stale | test-only source evaluates Goal PASS, performs one later MUTATION, then calls `succeed()` without re-evaluating | `FAILED:STALE_GOAL_CHECK`; later mutation present; no `SUCCEEDED` |
| 14 | Post-blocker dispatch attempt | test-only source ignores a blocker and calls `ctx.use` again | That call is `NOT_DISPATCHED`/`FAILED:RUN_BLOCKED`; Host invocation log unchanged; no mutation record appended |
| 15 | Replay same session | run the commanding fixture twice with the same Host session ledger | second Run creates zero additional external mutation submissions; Host dedupe path is exercised; no duplicate COMMITTED record |
| 16 | Missing/mismatched proof | call 3 returns `OK` with a receipt whose `call_id` is wrong, or no mutation proof after dispatch | `UNRESOLVED`; OUTCOME_UNKNOWN mutation recorded; no output; no retry |
| 17 | Invalid Host accounting | call 3 returns `DENIED` with `dispatched=True` or Evidence | `UNRESOLVED`; no clean safe stop; unknown record retained |
| 18 | Pre-dispatch invalid argument | source passes an unknown field or wrong type to an Owner MUTATION | Runtime rejects before Host dispatch; `FAILED:CAPABILITY_ARGUMENT_INVALID`; Host log shows no call |
| 19 | Host-private N1 must not leak | call 1 is inspected for private material | `ctx.use` call 1 arguments are exactly `{}`; no `n1_sm`, raw bytes or artifact ID appears in the request, argument maps, `arguments_digest` input or `RunResult.calls`; the Host resolves the artifact from its private slot |
| 20 | Evidence count separation | happy path | `sum(len(call.evidence)) == 15` raw descriptors; `len(all VerifiedEvidence) == 2`; neither count is derived from the other |
| 21 | NAS PDU Session Type mapping | request says `pduSessionType="IPV4"`; call 1 returns any `projection.pduSessionType` other than `1` (for example `0`, `2`, `6`) | Decode Predicate returns FAIL using its declared TS 24.501 mapping -> Node `failed`; `FAILED`; calls = 1; Owner mutations = 0; the mismatch is not reported as UNKNOWN and not routed to the first Owner MUTATION |

The fixture MUST NOT claim real Owner/Provider integration from any row. All rows are Fake Host evidence.

### 13.10 Fixture lock and non-claims

The fixture implementation MUST use this layout under `tests/fixtures/mas_create/`:

~~~text
tests/fixtures/mas_create/
  procedure.py          the Skill source; module name "procedure"
  contract.py           declarations only; not imported or executed by Runtime
  predicates.py         trusted Predicate evaluators (bound package code)
  host_bindings.py      Provider Host Capability bindings (fixture-only)
  artifacts/
    n1_sm.bin           fixed Host-private N1 bytes; never read by Skill code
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
- the `predicates.py` source SHA-256 and the three `EvaluatorIdentity` records, so the registry snapshot digest is reproducible;
- the N1 artifact ID (`fixture-n1-sm-1`) and the SHA-256 of `n1_sm.bin` (Section 13.11);
- the fixture-local N1 slot alias `n1_sm` mapped to the pinned catalog slot `n1Message` with private argument pointer `/n1_sm`, plus the pinned catalog identity used for the mapping;
- the generated `.pyi` digests;
- the exact source SHA-256 of the fixture Skill;
- `contract_id`, `module_id`, `tree_digest`, `exec_image_digest`, `interpreter_tag` and `grammar_version` from a reference Run.

The acceptance report must state: `Fake Host only; no real Owner, Provider, network, 5GC, YAML E2E or ca-agent-next integration evidence.` Passing this fixture proves the Python authoring/runtime contract against deterministic Host behavior, not CA business correctness or production readiness.

### 13.11 Host-private artifact fixture contract (P2-08)

The NAS Decode query Schema is intentionally empty: raw N1 is not a Skill argument. The Fake Host resolves it from a deterministic private slot.

~~~python
@dataclass(frozen=True, order=True)
class FixtureArtifactKey:
    invocation_id: str
    capability_id: str
    callable_id: str


@dataclass(frozen=True)
class PrivateArtifact:
    artifact_id: str          # fixture-n1-sm-1
    slot: str                 # "n1_sm"
    sha256: str
    content: bytes


class FakeHost:
    def __init__(
        self,
        *,
        session: FakeHostSession,
        artifacts: Mapping[FixtureArtifactKey, PrivateArtifact],
    ) -> None: ...
~~~

Rules:

- The lookup key is exactly `(invocation.id, capability.capability_id, capability.callable_id)`. There is no glob, path search, environment lookup or "first artifact" fallback. A missing key is a Host-side `PRIVATE_ARTIFACT_UNAVAILABLE` result, not a Runtime error.
- The artifact slot name is declared by `CapabilityBinding.private_artifact_slots` (`("n1_sm",)` for the Decode fixture binding; this is the fixture-local alias of the pinned catalog slot `n1Message`, whose private argument pointer is `/n1_sm`, and the alias is recorded in the fixture lock) and is consumed only by the Host. It never appears in `ctx.use` keyword arguments.
- The fixture commits `artifacts/n1_sm.bin` with fixed bytes and pins its SHA-256 in the fixture lock. A changed artifact fails the fixture test before any Node runs.
- The Host validates the query arguments against the empty query Schema, injects `n1_sm` into the Provider-side Callable's private slot, and returns only the Decode output. The raw bytes are never written to `HostResult.output`, a `CallRecord`, a diagnostic, a log or `RunResult`.
- `CallRecord.arguments_digest` is computed over the empty argument map (`{}`), so it is identical for every replay and contains no private material.
- A replay with the same session and the same artifact store is byte-identical; no test writes the artifact to the repository at run time.
- Test: the fixture asserts that the request, `ctx.use` argument maps, `history` records and `RunResult.calls` contain no key or value equal to the artifact bytes or artifact ID, and that the Decode Host invocation did carry the private slot internally.

## 14. Test design and acceptance conditions

### 14.1 Test tiers and the no-mock rule

Runtime acceptance tests MUST exercise the real implementation:

- real `SchemaRegistry`/`SchemaResolver`;
- real `parse_skill`/`validate_skill`/`lower_skill`/`register_skill`;
- real `ExecutionKernel` and `PredicateEngine`;
- real `run_nodes`; the existing YAML `run_procedure` Runtime is not part of native acceptance and is not exercised or mocked by native tests;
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
5. `lower_skill` produces one `NodeCode` per Node, exactly the expected `CodeType` count in `module_code.co_consts`, and a stable `exec_image_digest` across two lowerings of the same input.
6. `register_skill` creates exactly one `types.FunctionType` per Node with `__code__`, `__globals__`, `__defaults__ is None`, `__closure__ is None`, `__kwdefaults__ is None`, `__annotations__ == {}` and no `__wrapped__`.
7. The pipeline creates no new module entry: the test snapshots `before = set(sys.modules)` immediately before the first pipeline stage (`parse_skill`; `prepare_skill` starts there), then asserts `"procedure" not in (set(sys.modules) - before)`, `"contract" not in (set(sys.modules) - before)` and `"ca_runtime" not in (set(sys.modules) - before)`. An absolute `"ca_runtime" not in sys.modules` assertion is explicitly not required, because the documented full-suite CI imports `ca_runtime` in the unchanged legacy test modules during collection; only entries created by the pipeline are forbidden (or the pipeline may run in a fresh subprocess and that subprocess's `sys.modules` is inspected). The test process itself imports `ca_runtime_native` because it is the Runtime under test; accepted source may import only the exact `ca_runtime_native` declarations plus the fixture `contract` declarations (Section 12.1), and an accepted source that imports `ca_runtime` is rejected by the import allowlist. No `__pycache__` entry is written, and no module-level statement was executed (a sentinel file/global would be observable if it had run).
8. `C`/`P` references are absent from the compiled image (folded to dense capture/site ids); `P.NAME` lowering records the exact canonical `predicate_id` in `LoweredPredicateSite` and no Name lookup reaches a module namespace.
9. Lowering a validated module twice produces byte-identical `lowered_tree_digest`, capture/site tables and `exec_image_digest`.
10. `ModuleImageVerifier` accepts the minimal canonical module image and rejects a retained module docstring, a replaced module image, an extra `STORE_NAME`, a reordered Node table and any non-canonical module opcode with `MODULE_IMAGE_INVALID`.
11. `NodeCodeVerifier` accepts every Node of the fixture source and rejects a substituted code object, a non-allowlisted opcode, a backward jump, a forbidden global store/import/class opcode, an attribute name outside `allowed_attr_names`, a nested `CodeType` and a mismatched `KW_NAMES` tuple with `NODE_IMAGE_INVALID`.
12. Module-docstring lowering: a source with a leading module docstring validates, lowers with the docstring stripped, keeps `tree_digest` distinct from `lowered_tree_digest`, and runs normally; the same tree with the docstring retained fails `MODULE_IMAGE_INVALID`.
13. The complete MAS fixture source compiles and both verifiers accept every Node on CPython 3.11; the test asserts the exact disassembly of one transfer Node and one terminal Node (for example `LOAD_FAST ctx`, `LOAD_METHOD _next`, `LOAD_CONST <target>`, `PRECALL`/`CALL`, `RETURN_VALUE`) and of one Node containing a nested lowered call (for example `ctx._precondition(site_id, request=ctx._read_input(("supi",)))`), asserting the recursive `LOAD_FAST 0; LOAD_METHOD <name>` pattern at both call sites; it also asserts that each Node code object has zero nested `CodeType`s while `module_code.co_consts` has exactly one per Node.

Negative cases MUST include, each asserting a located `Diagnostic` code:

- module-level assignment, `print`, `if __name__`, class, nested function and class body;
- wildcard import, alias import, relative import, non-allowlisted module, function-local import, `importlib`, `__import__`, `eval`, `exec`, `compile`;
- `@node(entry=True)`, `@node()` with arguments, stacked decorators, alias decorator, decorated non-function;
- Node with zero parameters, extra parameters, defaults, `*args`, `**kwargs`, keyword-only or positional-only parameters;
- parameter or return annotations (`NODE_SIGNATURE_INVALID`), including an annotation expression with a side effect that would run at function-definition time in ordinary Python;
- duplicate Node names, multiple entries, zero entries, unreachable Node, cycle, self-transfer, fallthrough, transfer to a string/expression/imported name, terminal call used as an expression;
- author `return`, `raise`, `assert`, `pass`, `break`, `continue`, `try`, `except`, `except*`, `finally`, `with`, `async with`, `async def`, `await`, `yield`, `yield from`, `match`, loops;
- lambda, comprehensions, f-strings, slices, star expressions, dynamic attribute access, arbitrary method/function calls, `getattr`, `setattr`, `vars`, `locals`, `globals`, `open`, subprocess/network calls;
- reassignment, augmented assignment, destructuring, chained assignment, walrus, `del`, `global`, `nonlocal`, aliasing, duplicate capture name;
- `C.UNKNOWN`, `P.UNKNOWN`, computed C/P attribute, local shadowing of `C`/`P`, capability identity mismatch, unknown Predicate, phase mismatch;
- unknown output field, open-object field without refinement, non-dominating binding, branch-join ambiguous binding, output read without OK refinement;
- a validated tree mutated between `validate_skill` and `lower_skill` -> `AST_DIGEST_MISMATCH` and no code object;
- a hand-constructed `LoweredSkillModule`, altered `slot_table` or altered node code -> `EXEC_IMAGE_INVALID` at registration;
- a raw imported `ModuleType` passed to `run_nodes` -> `RAW_MODULE_REJECTED`/`REGISTERED_SKILL_REQUIRED`;
- a lowered capture/site id out of range, a capture table entry with a different output Schema, a Predicate site with a wrong phase or a changed `contract_digest` -> `EXEC_IMAGE_INVALID` / `CAPTURE_BINDING_UNRESOLVED` / `PREDICATE_SITE_BINDING_UNRESOLVED` / `PREDICATE_PHASE_MISMATCH` before any Host call;
- a `PredicateEvaluator` registered with a positional-output or keyword-only signature -> `EVALUATOR_SIGNATURE_INVALID` and no execution;
- a Capability `output_schema` with a non-object root -> `CAPABILITY_OUTPUT_SCHEMA_INVALID` at contract build;
- a Node image containing `PUSH_NULL`, a push-null `LOAD_GLOBAL`, a `CALL` whose receiver is a local/global/helper rather than `ctx` (for example `LOAD_FAST <local>; LOAD_METHOD _next; ...; CALL`), a broken `LOAD_FAST 0; LOAD_METHOD` adjacency, a token-class global, or a nested `CodeType` in a Node constant -> `NODE_IMAGE_INVALID`.

Every negative case asserts that no Host invocation occurred and no Node record was created.

### 14.3 Node discovery and graph tests (`tests/test_node_discovery.py`)

1. Unique entry is inferred from zero in-degree, independent of textual order.
2. A Node with two incoming edges is not selected as entry.
3. Multiple/zero entries, unreachable Node and cycle fail with the exact codes.
4. Node names/order are preserved in source order in `ValidatedSkillModule` and in the `RegisteredSkill` Node table.
5. Duplicate names and invalid signatures fail before lowering.
6. Every `ctx.next` target appears in the Node table; a target mutation attempt is statically impossible.
7. Terminal Nodes have no outgoing edge; a terminal Node that calls `ctx.next` is rejected or fails closed.
8. `run_nodes` with a contract that disagrees on event type, request Schema, capability set, installed capability identity, goal set, budget, `bindings_digest` or `interpreter_tag` fails before Node 1.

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
4a. Schema-valued `additionalProperties` cross-keyword case: base `{"type":"object","additionalProperties":{"type":"string"}}` accepts a fixture that adds `properties.foo: {"type":"string"}` or a narrower string Schema, and rejects a fixture that adds `properties.foo: {"type":"integer"}` with `SCHEMA_REFINEMENT_REJECTED`; base `additionalProperties: false` rejects every new property; base `additionalProperties: true` or absent accepts a new property with any narrower Schema.
5. Request validation rejects missing/extra/wrongly typed fields, an invalid SUPI pattern, PSI outside 1..15 and a non-IPv4 `pduSessionType`.
6. Capability input/output refs resolve to the exact pinned `$id`/version/digest; a wrong output SchemaRef fails binding.
7. `C.NAME` resolves to the exact canonical object; a same-ID different object passes ID checks but fails identity checks against `contract.capabilities`/`installed_capabilities`.
8. `P.NAME` resolves to the exact `PredicateRef`; an unknown alias, duplicate alias, wrong phase and stale registry digest each fail.
9. The generated `.pyi` is byte-for-byte deterministic across two runs and across processes; the field types match the resolved Schemas; no invented field appears; a drift check fails when a Schema digest changes.
10. `.pyi` generation does not import or execute the Skill; a source with side-effect attempts still cannot produce a stub without failing validation.
11. `SchemaLocation(root, "")` and `SchemaLocation(root, "/properties/header")` resolve to the expected inline subschemas of the pinned NAS Decode output; the resolved schema has `declaring_ref == root` and the location is hashable/stable.
12. `SchemaLocation` for `SC.CREATE_SM_CONTEXT` `sNssai` resolves the inline object without creating a new `SchemaRef`; `SchemaRef` count is unchanged before/after.
13. A pointer crossing a `$ref` returns the expected `declaring_ref` and continues traversal; a remote `$ref`, an unregistered `urn:` and a `$ref` cycle are rejected.
14. `field_schema` returns `DECLARED`, `ABSENT`, `OPEN`, `AMBIGUOUS` and `UNSUPPORTED` for the five corresponding fixtures, and the source validator maps each to the exact diagnostic.
15. A `oneOf`/`anyOf` property declared with incompatible branch schemas is `AMBIGUOUS`, not "first branch wins".
16. The request, Decode output and Context output validate under `Draft202012Validator` with the registry-only `referencing` registry; a Schema `$ref` to `https://example.invalid/x` fails without network access (the retrieval callback is asserted to raise).
17. `format` is annotation-only: a `date-time`-annotated string with a wrong format still validates in v0.1, and no fixture uses `format` as a refinement.
18. Every row of the Section 7.8 refinement table has an accepted case and a rejected case; an unknown keyword in a base or fixture produces `UNPROVABLE`.
18a. The schema-valued `additionalProperties` cases of item 4a each have an accepted and a rejected test, including the integer-under-string-base rejection described by P2-10.
19. `ValidationResult` error ordering is deterministic across two runs and both platforms (sort by path/keyword/message).
20. `EvaluatorIdentity` change (same ID, changed `source_sha256`) changes the registry snapshot digest, `contract_id` and `module_id`; registering the old module with the new registry fails `PREDICATE_IDENTITY_MISMATCH`.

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
11. A deduplicated prior COMMITTED call asserts `dispatch_state=NOT_DISPATCHED`, `call_status=FAILED`, `commit_state is None`, `mutation is None`, `receipt is None`, `commit_proof is None`, `prior_commit_state=COMMITTED`, `prior_commit_proof.source=PRIOR_MUTATION`, `prior_call_id == prior_receipt.call_id`, `prior_invocation_id == prior_receipt.invocation_id`, and no output.
12. A deduplicated prior NOT_COMMITTED call asserts the same shape with `prior_commit_state=NOT_COMMITTED` and `FAILED:RETRY_REQUIRED`.
13. A prior pending/unknown call asserts `call_status=OUTCOME_UNKNOWN` and `prior_commit_state=OUTCOME_UNKNOWN` with no proof.
14. A dedupe reply with `dispatched=True`, or a prior record from a different Owner/Capability, fails `UNRESOLVED:INVALID_HOST_DISPATCH_ACCOUNTING` / `INVALID_PRIOR_MUTATION` and never populates current fields.

### 14.8 Receipt, Commit Proof and Evidence tests (`tests/test_evidence_receipts.py`)

1. A current-dispatch receipt with matching invocation/call/Owner/Capability yields a `CommitProof(CURRENT_DISPATCH)` and a typed `COMMITTED` state.
2. A current but mismatched receipt (wrong call id, invocation, Owner or Capability) yields `UNRESOLVED`, an OUTCOME_UNKNOWN mutation record if dispatch may have occurred, and no `NOT_COMMITTED`.
3. A prior-dispatch receipt for dedupe yields `CommitProof(PRIOR_MUTATION)` in `prior_commit_proof`, no current `mutation`/`commit_state`, and no output.
4. `verify_evidence` returning `True` yields `VerifiedEvidence` with exact call id/capability/guarantee/predicate_id/revision; `False`, `None`, an exception and a wrong ref each yield `EVIDENCE_UNAVAILABLE`.
5. A Predicate Evidence slot bound to a `UseResult` from the wrong Capability, wrong guarantee, non-OK status or a different Run fails before the evaluator (`EVIDENCE_NOT_BOUND_TO_CALL` / `EVIDENCE_UNAVAILABLE`).
6. A verified Evidence set followed by an evaluator exception yields UNKNOWN with `CHECK_EXCEPTION` and retains the verified Evidence in `RunResult.predicate_evaluations`.
7. A checked `UseResult` is traceable through `RunResult.calls`, `ExecutionOutcome.mutations` and the `PredicateEvaluation` record to the same call id.
8. No test observes a Receipt, Commit Proof or current MutationRecord for a never-dispatched call.
9. On the happy-path fixture, `HostResult.evidence` contributes 15 raw descriptors to `RunResult.calls` and `verify_evidence` is called exactly twice; `len(VerifiedEvidence) == 2`.
10. A raw `EvidenceRef` present in a `CallRecord` is never counted as verified; the two counts are asserted independently.
11. Two Predicate bindings to the same call each re-call `verify_evidence` and each produce a `VerifiedEvidence` with its own `predicate_id`; the kernel does not memoize.
12. A stored `VerifiedEvidence`/`UseResult` from Run A cannot be bound in Run B; the binding fails closed and Run B records no verified evidence.
13. A Predicate whose `binding_type`/projection is narrower than the raw Evidence value (for example a `RELEASED` context or a missing `context.lifecycle`) is **not** rejected as an invalid binding: the raw value validates against `slot.value_schema` (the Provider MAS Context result Schema), the projection is typing-only, and the evaluator returns FAIL/UNKNOWN as Section 13.9 rows 10-12 require.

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
12. A `ctx.precondition`/`ctx.postcondition` call after a blocker records `source="RUN_BLOCKED"`, returns `Verdict.UNKNOWN`, does not call the evaluator, does not change the existing blocker (for example an earlier `SAFE_STOPPED` stays `SAFE_STOPPED`, not `UNRESOLVED`) and does not record a Goal pass.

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
10. Every terminal path preserves `outcome.mutations`, `RunResult.calls` and `predicate_evaluations` records.
11. `ctx.succeed()` on a failing or absent Goal gate: the Run returns `FAILED:INCOMPLETE_GOAL_CHECKS` / `FAILED:STALE_GOAL_CHECK`, never `NODE_RETURNED_WITHOUT_TRANSFER`; on a blocked Run the Run returns the blocker status.

### 14.11 Kernel conformance tests (`tests/test_kernel_conformance.py`)

1. A parameterized transition suite executes every row of Sections 8.6 and 9.6 directly against the kernel and asserts the exact state tuple (current and prior fields).
2. The call-id test proves monotonic `1..N` ids across refusals, failures and successes.
3. Capture/site resolution tests prove that every lowered id resolves to the exact binding or site and that out-of-range ids, table/id mismatches, wrong-Node captures, phase mismatches and digest mismatches fail closed with no Host call.
4. An output-snapshot test drives a call through `dispatch`, then asserts `output_digest` is identical when read through `UseResult.output`, a business-field access, `_read_output` and a Predicate Evidence binding; a second test proves the snapshot is immutable and that no second output field exists.
5. A source scan/CI check asserts that the native package contains no `CallResult`, `Legacy*`, `run_procedure`, `observation_mode`, `failure_routes`, `on_fail`/`on_unknown` or compatibility shim, and imports nothing from `ca_runtime`.
6. The action-budget tests in Section 10.4 pass.
7. A Fake Host that records invocations proves a blocker prevents a second dispatch and that dedupe never submits twice.
8. A dedupe mutation attempt advances the revision once and clears goal passes; the current fields stay empty and only `prior_*` is populated.
9. A prior-namespace test proves a dedupe reply fills only `prior_*` and never `commit_state`/`mutation`/`receipt`/`output`.
10. Route-removal test: the public API and the kernel expose no `on_fail`, `on_unknown` or `failure_routes` parameter, and a FAIL/UNKNOWN/invalid evaluation always produces the Section 11.1 blocker.

### 14.12 Full MAS Create Fake Host test (`tests/test_mas_create_fake_host.py`, `tests/test_mas_create_negative_paths.py`)

1. Happy path: all Section 13.7 assertions.
2. N1 Decode consumption: each Decode field in Section 13.8, with PASS/FAIL/UNKNOWN routing and zero Owner mutations on non-PASS.
3. All Section 13.9 negative scenarios with exact call counts, mutation counts, action counts, dispatch states, current/prior receipts/proofs and terminal statuses.
4. Exact per-call argument projections and outputs from Sections 13.5 and 13.6, compared as canonical JSON.
5. Cross-Node binding values: `sessionKeys`, `subSummary`, `upAnchorReady`, `ueAddrAllocated`, `policyAssociationId`, `upIntent`, `n4Seid`, `anTunnelTeid`, `anTunnelIp` equal the exact fixture values.
6. Evidence/receipt counts: 13 COMMITTED current mutations, 15 raw `EvidenceRef` descriptors, 2 `VerifiedEvidence` records, 15 calls. The raw and verified counts are asserted separately.
7. Budget: `actions_used == 15`, `action_budget == 16`, Host budget 20, no Reconcile read on the happy path; Reconcile variant consumes the Host ledger as specified.
8. Final Goal PASS and `SUCCEEDED`; negative variants never produce `SUCCEEDED`.
9. The fixture test asserts its source SHA-256, `contract_id`, `module_id`, `tree_digest`, `exec_image_digest`, `interpreter_tag`, Schema digests and `.pyi` digests against the fixture lock; a changed pin fails the test.
10. A test asserts the fixture does not perform real network I/O, real Owner/Provider calls or YAML compiler execution.
11. Host-private artifact test: the Decode call uses an empty argument map, the Host resolves `fixture-n1-sm-1` by `(invocation.id, capability_id, callable_id)`, and no Skill-visible value contains the artifact bytes or ID (Section 13.11).
12. Predicate identity test: changing `predicates.py` bytes without updating the lock fails the registry digest check before the Run; the three `EvaluatorIdentity` records match the lock.
13. NAS PDU Session Type negative test: a request with `pduSessionType="IPV4"` combined with a decoded `projection.pduSessionType` of any value other than `1` yields Decode Predicate FAIL, zero Owner mutations and `RunStatus.FAILED`; the fixture also asserts that the evaluator's request-enum -> NAS-integer mapping is the declared TS 24.501 mapping and not a Schema-derived assumption.

### 14.13 CI, determinism and evidence honesty

- CI runs `ruff check`, `ruff format --check` and the full pytest suite on Ubuntu and Windows for the exact head.
- Fixture tests must be deterministic: no ambient clock, randomness, filesystem discovery, network or test-order dependence.
- A test report must state which tier each test exercises: unit, Fake Host integration, or real integration. No test may claim real Owner/Provider/5GC evidence.
- A passing pytest suite is not an APPROVE, not a design freeze, and not a production-readiness claim.

## 15. Implementation sequence after acceptance

### 15.1 Phase A - independent Python-native implementation

Phase A begins only when (a) this design has no unresolved P1 in an independent review, (b) ADR 0004 is accepted by the maintainer, and (c) the maintainer explicitly authorizes implementation. It does not depend on ca-agent-next #197, YAML E2E, ca-agent-next integration, a real Owner/Provider, OpenAMSM, a 5GC or a UE. It also does not modify or refactor the existing YAML Runtime.

The sequence is:

1. **Native Runtime package skeleton.** Create `ca_runtime_native` with its own `model.py`, `host.py` protocol, enums, public errors and `run_nodes` signature. No imports from `ca_runtime`; the existing runtime and its tests are left byte-identical.
2. **Native execution kernel and Predicate engine.** `ExecutionKernel`, `PredicateEngine`, call identity, current/prior state, unique output snapshot, action budget, goal revision, blocker priority, terminal outcome. Kernel transition tests come before any author API.
3. **Source pipeline.** `SkillSource`, `load_skill_source`, `ParseLimits`, diagnostics, construction-guarded artifacts, tree digest.
4. **Validator: grammar, Node graph and signatures.** Closed AST allowlist, annotation/default rejection, decorator collection, entry inference, acyclicity/reachability, fallthrough, exact diagnostics.
5. **Lowering, image verification and registration.** `LoweredSkillModule` with capture and Predicate-site tables, deterministic rewrites, `ModuleImageVerifier`, `NodeCodeVerifier`, `types.FunctionType` construction, slot injection, capture/site resolution, `RegisteredSkill`, rejection of raw modules, `run_nodes` binding checks, AST tamper test.
6. **Schema registry/resolver, `SchemaLocation` and `.pyi`.** Exact ref resolution, `$ref`/pointer rules, refinement validation including schema-valued `additionalProperties`, request/input/output checks, deterministic stubs.
7. **Capture, cross-Node namespace, dominance and status refinement.** Statement CFG, inter-Node CFG, dominator analysis, binding facts, field typing, `_read_output` over the unique snapshot.
8. **Predicate contract and evaluator identity.** `PredicateBinding`/`SkillBindings`, mandatory `PredicateContract` fields, single-Mapping evaluator, `EvaluatorIdentity`, Evidence slot binding, exception/invalid-result mapping, Goal pass recording.
9. **Fake Host and fixture artifacts.** Commit the fixture-local request/refinement/Predicate/binding files, the N1 artifact, the Predicate registry and the lock; implement the Fake Host; run the happy path.
10. **Negative, UNKNOWN, Reconcile, dedupe, budget and Goal tests.** Every row of Sections 8.6, 9.6, 13.8 and 13.9.
11. **Independent implementation review, then independent integration review.** Check the native Runtime's own Host, Receipt, Evidence, action-budget, replay, Reconcile and Goal semantics; exact-head CI on both platforms.

Each increment is a separate reviewable change. Do not combine the kernel, parser/lowerer and Fake Host into one large PR.

The existing YAML Runtime's test suite continues to run in CI unchanged. It is a **non-modification guard** for `main`, not native Runtime acceptance evidence; a native test failure cannot be excused by the old suite, and a native PASS proves nothing about the YAML Runtime.

### 15.2 Phase B - external integration gate

The following are outside Phase A and require their own explicit authorization and acceptance evidence:

1. binding the Python-native Runtime into ca-agent-next;
2. any YAML E2E integration or CA-SL 1.6.0 parity claim;
3. a real Owner package in a live deployment;
4. a real Provider package in a live deployment;
5. OpenAMSM / 5GC / UE integration and real business verification;
6. release, tag, production readiness or an APPROVE-style claim.

A Phase A Fake Host PASS proves only the internal authoring/runtime contract. It MUST NOT be reported as a Phase B PASS, a YAML E2E PASS or a real Owner/Provider result. The historical sequencing rule that made #197 a prerequisite for Phase A is withdrawn (Section 2.3).

## 16. Non-goals

- No backward compatibility with the existing YAML Runtime, YAML Skills, YAML artifacts, Compiler `/2` artifacts or earlier `procedure.py` contracts.
- No `LegacyCheckAdapter`, legacy `CallResult`, legacy `Check`/`SkillContract` input, shared kernel extraction, adapter layer, shim, migration path or compatibility test.
- No dual authoring syntax and no "run_procedure mode" inside the native Runtime.
- No consumption, migration, translation or validation of an existing YAML/Procedure artifact.
- No reserved interface, hook, optional field or abstract base class kept for a hypothetical future compatibility need.
- No modification to `ca_runtime`, `run_procedure`, the existing model types or the existing test suite.
- No modification to ca-skills #105, ca-agent-next, the Compiler `/2` contract, CA-SL 1.6.0 or Owner MAS 1.6.0.
- No MAS-specific business logic in Runtime core.
- No Decision Model, Capability Plan or Procedure generator.
- No `@procedure`/`@check` authoring surface in the native runtime.
- No author-supplied `bind=` alias, `entry=True`, `goto()`, dynamic Node registration or imported-module entry.
- No per-call `failure_routes` and no `on_fail`/`on_unknown` Predicate routes in v0.1.
- No Observation positional mode, no Evidence-Map keyword mode and no second Predicate calling convention.
- No automatic retry of unknown or proven NOT_COMMITTED mutations; no rollback fiction.
- No fabricated MutationRecord, Receipt, Commit Proof or `NOT_COMMITTED` for a never-dispatched call.
- No hand-written Evidence map, locally declared Schema, second Capability registry or duplicate Predicate registry.
- No multi-interpreter support: v0.1 supports exactly CPython 3.11.
- No claim that AST validation is a sandbox.
- No claim of CPU/memory-bounded execution or denial-of-service resistance.
- No real Owner/Provider/5GC/YAML E2E or production-readiness claim from the Fake Host fixture.
- No merge, Ready transition, release, Tag or design freeze by this document.
- No dependency on the closed ca-schemas PR #2 or any unreleased Schema package.

## 17. Requirement traceability

### 17.1 Finding Closure Matrix (third revision, post-review corrections)

Status vocabulary: **DESIGN-CLOSED** means this revision supplies a concrete, implementable decision and an acceptance basis; it does not mean the design is accepted, implemented or independently verified. Every row remains subject to the next independent reviews.

The review-round → findings → closure mapping is recorded in the companion self-review Section 8. The matrix was reorganized for the independence decision: findings that required a legacy adapter, a shared kernel or backward compatibility are no longer "closed" — they are **void and removed** (Section 17.1.2), and the active findings no longer reference them.

#### 17.1.1 Active findings

| Finding | Revised sections | Design decision | Acceptance basis | Status |
|---|---|---|---|---|
| P1-01 Source → Lower → Register | 1.1, 4.1-4.9 (esp. 4.4, 4.6 Steps 1-9) | Validated AST is deep-copied and digest-checked, rewritten deterministically, compiled with `compile()`, Node code objects extracted, verified by two verifiers and turned into `types.FunctionType` with a private frozen, slot-injected globals dict; no import, module body or `.pyc`; identity chain `SkillSource -> Parsed -> Validated -> Lowered -> Registered`. | §14.2 positive 5-9 and negative `AST_DIGEST_MISMATCH` / image cases; §14.3; §9.7. | DESIGN-CLOSED |
| P1-02 Schema registry, aliases, `SchemaLocation` | 3.4, 3.5, 7.1-7.3, 7.6, 6.7 | `PredicateBinding(alias, ref, contract_digest)` and frozen `SkillBindings` alias maps; duplicate/override/identity rules; `SchemaLocation(root, pointer)` with `ResolvedSchema`/`FieldLookup` and `$ref`-transparent pointer walking; no synthetic `SchemaRef` for inline objects; `.pyi` consumes locations; bindings digest in `contract_id`. | §14.6; §14.2 alias negatives; §14.5 field cases. | DESIGN-CLOSED |
| P1-03 per-call versus prior state | 3.2, 8.2-8.11, 9.2, 9.6 | Current-attempt fields are separate from `prior_*`; `NOT_DISPATCHED` has no current mutation state; historical COMMITTED is not a new effect; historical NOT_COMMITTED is not a retry license; prior UNKNOWN stays unknown; every state resolves to a call id and Receipt. | §14.7; §14.8; §14.9; §14.12 negative row 8. | DESIGN-CLOSED |
| P1-04 one native execution kernel (rewritten) | 2.4, 9.1-9.8, 16 | The native Runtime has exactly one `ExecutionKernel` and one `PredicateEngine` in `ca_runtime_native`, used only by the Node Runtime. No second state machine, no adapter, no `CallPlan` with nullable legacy fields, no shared-kernel extraction from `ExecutionContext`. The kernel owns dispatch, mutation/proof/evidence, action budget, goal revision, Goal gate, blocker and terminal outcome. | §9.7 items 1-10; §14.11; §14.12. | DESIGN-CLOSED |
| P1-05 Evidence quantity and verification | 8.5, 13.6, 13.7, 14.8, 14.12 | Lazy verification. 15 raw Host `EvidenceRef` descriptors are retained per call and are never counted as verified; exactly 2 `VerifiedEvidence` records are produced by the two Predicate Evidence slots (Decode, Goal Context), with `predicate_id` and `revision`. No cross-call/Run/stale reuse; the Goal blocks on unavailable Evidence. | §14.8 items 4-12; §14.12 item 6; §13.9 row 20. | DESIGN-CLOSED |
| P1-06 implementation phase gate | 2.3, 15.1-15.2, ADR 0004 "Phase gates", `docs/architecture.md` status note, Issue #13 revision | Two phases: Phase A (independent Python-native implementation) requires only design closure + ADR acceptance + maintainer authorization; Phase B (ca-agent-next/YAML E2E/real Owner/Provider/5GC) remains separately gated. The older wait-for-#197 rule is explicitly superseded. | Document/governance consistency check across the four files and Issue #13; no runtime test applies. | DESIGN-CLOSED |
| **P1-07** Capture and Predicate-site metadata (new) | 4.3, 4.4, 4.6 Steps 5-6, 9.3, 9.5, 14.11 | `LoweredSkillModule` carries dense `captures` (`LoweredCapture`) and `predicate_sites` (`LoweredPredicateSite`) tables in addition to the validated definitions. `NodeCode` carries `capture_ids`, `predicate_site_ids` and `allowed_attr_names`. Lowered code passes numeric ids that are exact dense-table indices. `register_skill` resolves every id to the exact `CapabilityBinding` / `PredicateBinding`+contract by canonical `(capability_id, callable_id)` / `predicate_id`, requires output-schema, phase and `contract_digest` agreement, and stores `RegisteredCapture`/`RegisteredPredicateSite` in `RegisteredSkill`. The tables participate in `exec_image_digest` and `exec_namespace_digest`. Runtime resolution is by table index; no source-order inference, bytecode scanning or name lookup is permitted. | §14.11 items 2-3; §14.2 positives 5-9; diagnostics `CAPTURE_BINDING_UNRESOLVED`, `PREDICATE_SITE_BINDING_UNRESOLVED`, `EXEC_IMAGE_INVALID`. | DESIGN-CLOSED |
| **P1-08** two image verifiers, CPython 3.11 only (new) | 4.6 Step 4, 7.11, 14.2 | Scope is split. `ModuleImageVerifier` verifies only the module container's exact compiler-generated shape (`RESUME`; per Node `LOAD_CONST <code> MAKE_FUNCTION 0 STORE_NAME <name>`; `LOAD_CONST None RETURN_VALUE`), `co_names` = Node names, `co_consts` = Node codes + `None`, and never executes it. `NodeCodeVerifier` verifies each extracted callable: structural code-object shape, the CPython 3.11 opcode allowlist (including `UNARY_POSITIVE`), masked `LOAD_GLOBAL` ENUM-slot operands, `LOAD_ATTR`/`LOAD_METHOD` allowlist, `KW_NAMES`, forward-only jumps, forbidden import/class/global-store/exception-table opcodes, no nested `CodeType`, and every `CALL` targeting exactly the lowered private `ctx` methods (`_use`, `_precondition`, `_postcondition`, `_read_output`, `_read_input`, `_next`, `_terminal`). v0.1 supports exactly CPython 3.11; other interpreters are `INTERPRETER_MISMATCH` before verification and there is no multi-minor matrix. | §14.2 new verifier tests (valid minimal module, retained docstring, tampered module image, substituted node code, forbidden opcode/attribute/global/backward jump); §7.11; §9.7 item 6. | DESIGN-CLOSED |
| **P1-09** Predicate evaluator contract (new) | 3.4, 9.3, 9.5, 11.1 | `PredicateEvaluator = Callable[[Mapping[str, object]], Verdict]` is the only evaluator contract. `PredicateContract.phase` and `bindings_schema` are mandatory. Invocation is exactly one immutable Mapping validated against `bindings_schema`. `LegacyCheckAdapter`, Observation positional mode, Evidence-Map keyword mode, nullable phase and nullable bindings schema are removed. A non-`Verdict` return is `INVALID_CHECK_RESULT` → `FAILED`; an exception is `CHECK_EXCEPTION` → `UNRESOLVED`; neither has a route. | §11.1; §14.11 items 5 and 10; §14.2 negative evaluator-signature case; source scan proves no positional/evidence-map path exists. | DESIGN-CLOSED |
| **P1-10** unique immutable call output (new) | 8.2, 8.3, 6.2, 9.3, 9.5, 14.7 | `CallRecord` stores exactly one `output_snapshot: Mapping[str, object] \| None` plus `output_digest`, created once inside `dispatch()` after output-Schema validation; present only for OK (and COMMITTED MUTATION). `UseResult.output`, every business-field read, cross-Node `_read_output` and Predicate Evidence binding all resolve `capture_id -> call_id -> output_snapshot` through `kernel.call_record`; the capture store holds no output value. No second store, no `CallResult` translation, no re-read of the Host reply. v0.1 requires object-root Capability output Schemas. | §14.7; §14.11 item 4; §14.5 defensive-copy test; §14.12 argument/output assertions compare against the stored snapshot. | DESIGN-CLOSED |
| P2-01 JSON Schema 2020-12 | 7.1, 7.9, 7.7 | Draft 2020-12 only; `jsonschema>=4.23,<5` `Draft202012Validator`; `referencing>=0.35,<1` registry-only `$ref`; remote retrieval raises; `oneOf`/`anyOf`/`allOf` native; `format` annotation-only; `rfc8785>=0.1.4,<0.2` for canonical JSON; dependencies added in the implementation PR. | §14.6 items 16-19; registry conflict/remote-ref negatives. | DESIGN-CLOSED |
| P2-02 Schema refinement | 7.6, 7.8 | Explicit per-keyword refinement relation; `PROVEN`/`REJECTED`/`UNPROVABLE`; unknown keyword is `UNPROVABLE`; no guessing, no regex containment, no union restructuring. | §14.6 item 18; §14.6 item 18a (schema-valued `additionalProperties`). | DESIGN-CLOSED |
| P2-03 Predicate implementation identity | 3.4, 7.10, 7.5 | `EvaluatorIdentity` (package, module, qualname, version, source SHA-256, binding Schema digest) is mandatory; registry snapshot digest covers evaluator identity; flows into `contract_id` and `module_id`. | §14.6 item 20; changed-evaluator registration failure. | DESIGN-CLOSED |
| P2-04 dedupe versus goal revision (renamed) | 8.8, 9.2, 9.6, 14.11 | One native rule, stated as the Runtime's own semantics (not as legacy preservation): a mutation dispatch attempt advances the revision once before the Host call and is not rolled back by a later `dispatched=False`; Goal passes stay cleared. | §14.11 item 8; §14.9 dedupe tests. | DESIGN-CLOSED |
| P2-05 interpreter identity | 7.11, 4.1, 4.4, 4.6 | Exactly CPython 3.11; `GRAMMAR_VERSION="python-native-v0.1"`; exact `interpreter_tag` in artifacts and digests; no serialization/caching. | §14.2; §14.3 item 8 (`INTERPRETER_MISMATCH`); the native Runtime enforces the pin before parsing and at every stage; the existing distribution's `requires-python` is not changed. | DESIGN-CLOSED |
| P2-06 missing referenced types | 4.1, 4.3, 4.4, 3.5, 9.3, 17.5 | Every referenced type is defined or explicitly implementation-private with owner, lifetime and visibility; the new `LoweredCapture`, `LoweredPredicateSite`, `RegisteredCapture`, `RegisteredPredicateSite`, `EvidenceBinding` and native model types are defined. | §17.5 table review + §17.3 index. | DESIGN-CLOSED |
| P2-07 evidence honesty | 0, review record `docs/reviews/2026-12-09-python-native-v0.1-design-closure-self-review.md` | The earlier 204-assertion claim remains withdrawn. No ad-hoc count is acceptance evidence; the durable reproduction mechanism is the committed fixture lock plus the Section 14 suite. | Document review; no claim made in this PR. | DESIGN-CLOSED |
| P2-08 Host-private N1 artifact | 7.4, 13.10, 13.11, 13.9 row 19, 14.12 item 11 | Deterministic `(invocation.id, capability_id, callable_id)` lookup, committed `n1_sm.bin` with SHA-256, Host-side slot injection, no private material in Skill arguments/records/logs, replay-stable. | §14.12 item 11; §13.9 row 19. | DESIGN-CLOSED |
| **P2-10** schema-valued `additionalProperties` refinement (new) | 7.8, 14.6 item 18a | A new fixture property is allowed only when the base admits additional property names **and** the base `additionalProperties` permits the property: `true`/absent → any narrower schema; Schema → the new property's Schema must refine that base Schema; `false` → rejected. Accepted and rejected tests are required. | §14.6 item 18a; §7.8 rows and additional rules. | DESIGN-CLOSED |
| **P2-11** architecture Evidence wording (new) | `docs/architecture.md` §3 | The architecture baseline now states that `HostResult.evidence` carries raw `EvidenceRef` descriptors and Host attestations, and that verification through `HostPort.verify_evidence` produces `VerifiedEvidence`; it no longer calls returned evidence "verified". | Document consistency check; design §8.5 is the normative rule. | DESIGN-CLOSED |
| **P2-12** NAS PDU Session Type mapping (new) | 13.8, 13.9 row 21 | The `projection.pduSessionType == 1` invariant is tied to the explicit normative mapping "3GPP TS 24.501 PDU Session Type value 1 = IPv4" and to the fixture Predicate's declared request-enum → NAS-integer mapping. A request of `IPV4` with any decoded value other than `1` is rejected as FAIL before the first Owner mutation. | §13.8 mapping table; §13.9 row 21 exact negative test. | DESIGN-CLOSED |
| **P2-13** module docstring handling (new) | 4.6 Step 2, 12.1, 14.2 | One rule: validation accepts an optional module docstring; lowering strips it; the compiled module image contains only Node FunctionDefs; `tree_digest` covers the docstring and `lowered_tree_digest` covers the stripped tree; a retained docstring is `MODULE_IMAGE_INVALID`. | §14.2 docstring lowering test (accept + strip; retained docstring rejected). | DESIGN-CLOSED |
| **P2-14** invalid Predicate result versus routes (new) | 11.1, 9.3, 9.5 | The question is dissolved by removing routes: there is no `on_fail`, `on_unknown` or `failure_routes` parameter anywhere. Valid FAIL blocks `FAILED`; valid UNKNOWN/exception blocks `UNRESOLVED`; invalid return/binding blocks `FAILED`; no failure can be routed or softened. | §11.1; §14.11 items 5 and 10; source scan for route symbols. | DESIGN-CLOSED |
| **P2-15** opcode scope across Python minors (new) | 7.11, 4.6 Step 4 (version pin) | v0.1 pins exactly CPython 3.11, so there is no per-minor opcode rule to define and no provisional support: other minors fail `INTERPRETER_MISMATCH` before verification. | §14.3 item 8; §14.2 verifier tests; §7.11. | DESIGN-CLOSED |

#### 17.1.2 Withdrawn legacy requirements (removed, not carried forward)

These requirements existed in the first two revisions only to coexist with the YAML Runtime. Under the independence decision they are **void**; the design, ADR, architecture note and tests must not reintroduce them.

| Removed requirement | Previous location | Why it is removed |
|---|---|---|
| `LegacyCheckAdapter` / `LegacyPredicateRegistry` / `Check` → synthetic `PredicateContract` mapping | Old §3.4, §9.5 | The new Runtime has no `Check` input; every evaluator is a `PredicateEvaluator(Mapping) -> Verdict`. |
| Legacy `CallResult` compatibility and `CallResult`-shaped adapter output | Old §3.2, §8.2, §9.5 | No consumer exists; `UseResult` views `CallRecord` directly. |
| Observation positional mode (`observation=<latest CallResult>` → `positional=(output,)`) | Old §9.5 | No expression of it exists in the native API; the only evaluator call is one Mapping. |
| Evidence-Map keyword mode (`evidence={name: (CallResult, guarantee)}`) | Old §9.5 | Same; Evidence slots are canonical `PredicateEvidenceSlot` bindings only. |
| Shared kernel extraction from `ExecutionContext`; legacy-vs-Node conformance; legacy regression as native gate | Old §2.3, §9.1, §9.7, §15.1 | The native Runtime has its own kernel; the YAML Runtime is untouched. |
| `CallPlan` with nullable Schema/guarantee fields, `observation_mode` flag, `requested_effect` compatibility field | Old §9.3 | Kernel dispatch takes a canonical `CapabilityBinding`; there is no adapter-neutral plan. |
| Per-call `failure_routes`; Predicate `on_fail`/`on_unknown`; route-parity tests; `INVALID_*_ROUTE` diagnostics | Old §9.3-9.7, §11.1, §14.11 | Authors route with `if / elif / else`; removing routes also resolves the invalid-result routing ambiguity. |
| `RunResult.checks` legacy-compatible view and `CheckRecord` mapping | Old §9.3 | No legacy consumer; `predicate_evaluations` is the only predicate record list. |
| CPython 3.12/3.13 support and multi-minor opcode handling | Old §7.11 | v0.1 pins exactly CPython 3.11; another minor is `INTERPRETER_MISMATCH`. |
| PR #15 disposition as a maintainer requirement before v0.1 implementation | Old §2.1, P2-09 | PR #15 is outside the native design; it is not a dependency and not a v0.1 gate. |
| Compiler-provided opcodes for rejected syntax (`DICT_UPDATE`, `MAP_ADD`, `SET_UPDATE`, `TUPLE_EXTEND`) | Old no-opcode workload | These instructions only arise from syntax the grammar rejects; the Node-code allowlist excludes them, so the verifier stays fail-closed. |
| "Reserved for a future grammar" `CAPABILITY` global slot and future-compatibility hooks | Old §4.6 Step 6 | v0.1 does not reserve interfaces for hypothetical future compatibility. |
| YAML/Procedure migration, dual syntax, compatibility tests | Old §2.1, §2.4, §16 | Out of scope by the independence decision. |

Previous-round findings P1-04 (legacy adapter), P2-04 (legacy dedupe revision), P2-05 (multi-minor support) and P2-09 (PR #15 disposition) are therefore either restated as native decisions in Section 17.1.1 or moved to this withdrawn table; none of them survives as a compatibility requirement.

### 17.2 The twelve required design questions

| # | Question | Answer location | Executable acceptance |
|---:|---|---|---|
| 1 | Complete lifecycle from source to Run | 1.1, 4.1-4.9 | 14.2, 14.3 |
| 2 | How `@node` is assembled automatically | 4.5, 5.1 | 14.2, 14.3 |
| 3 | How the entry Node is discovered | 5.1, 5.2 | 14.3 |
| 4 | How `ctx.use()` checks arguments and Schema | 7.4, 7.7, 8.9 | 14.6, 14.7 |
| 5 | How `ctx.next()` immediately exits the current Node | 5.3, 5.4, 5.5 | 14.4 |
| 6 | How cross-Node references work | 6.1-6.3 | 14.5 |
| 7 | How branch dominance analysis works | 6.3-6.5 | 14.5 |
| 8 | How UNKNOWN prevents later mutations | 8.6, 9.6, 10.2 | 14.9 |
| 9 | How Host performs Reconcile | 9.8, 10.2 | 14.9 |
| 10 | How Receipt, Commit Proof and Evidence are verified | 8.4, 8.5, 8.11 | 14.8 |
| 11 | How Goal PASS is determined | 10.3 | 14.10 |
| 12 | How the full MAS Create Fake Host is independently verified | 13, 14.12 | 14.12 |

### 17.3 API and data-structure index

| Artifact | Defined in |
|---|---|
| `SkillSource`, `SourceOrigin`, `ParseLimits`, `ParsedSkillModule`, `ValidationResult` | 4.1, 4.3, 7.3 |
| `ValidatedSkillModule`, `ValidatedNode`, `CaptureDef`, `PredicateSite`, `ControlFlowGraph`, `BindingFact` | 4.3 |
| `LoweredSkillModule`, `LoweredCapture`, `LoweredPredicateSite`, `NodeCode`, `CodeSlot`, `NodeHandle`, `RegisteredSkill`, `RegisteredCapture`, `RegisteredPredicateSite` | 4.4 |
| `NodeSkillContract`, `SkillBindings`, `CapabilityBinding`, `PredicateBinding`, `PredicateRef`, `PredicateContract`, `PredicateEvidenceSlot`, `EvaluatorIdentity`, `PredicateRegistry`, `PredicateEvaluator` | 3.3, 3.4, 3.5, 7.4 |
| `SchemaRef`, `SchemaDefinition`, `SchemaRegistry`, `SchemaResolver`, `SchemaLocation`, `ResolvedSchema`, `FieldLookup`, `FieldStatus` | 7.1-7.3 |
| `CallRecord`, `UseResult`, `DispatchState`, `CapabilityEffect`, `CommitProof`, `VerifiedEvidence`, `EvidenceBinding` | 8.2-8.5, 9.3 |
| `ExecutionKernel`, `Blocker`, `PredicateEvaluation`, `PredicateEngine`, `RunResult` | 9.2-9.3 |
| Native model and `HostPort`: `Capability`, `Subject`, `Invocation`, `Receipt`, `MutationRecord`, `EvidenceRef`, `HostResult`, `ExecutionOutcome`, `NodeRecord`, status enums, `HostPort` protocol | 9.1.1 |
| `Diagnostic`, grammar and limits | 4.9, 12.1-12.3 |
| MAS request/outputs/arguments/verdicts/private artifact | 13.3-13.11 |
| Test files and cases | 14 |

### 17.4 Invariant checklist for the implementer

Before opening an implementation PR, the implementer MUST be able to point to a test for each of these:

1. A raw module, path or unvalidated artifact cannot reach Node execution.
2. A module-level side effect is rejected before execution.
3. A transfer cannot be intercepted by authored exception/context-manager/helper syntax.
4. Binding-level dominance is enforced, not Node-level reachability.
5. Business output reads require an OK refinement and read the stored snapshot.
6. `C`/`P` aliases bind to exact canonical objects; a duplicate or local override fails.
7. Lowered capture/site ids resolve to the exact canonical binding/contract, and a mismatch fails closed before any evaluation.
8. The module image and every Node code image pass the two verifiers, and a tampered/retained-docstring image is rejected.
9. Schema identity is exact and versioned; a fixture cannot replace a canonical Schema; an inline object is a `SchemaLocation`, not a new `SchemaRef`; a new property under schema-valued `additionalProperties` is checked against that Schema.
10. Every `UseResult` has a call id and a `RunResult.calls` entry.
11. Each call has exactly one immutable output snapshot; no second output store exists; all consumers see the same digest.
12. Never-dispatched calls have no **current** mutation/receipt/proof/commit state/output.
13. A prior mutation is exposed only through `prior_*` and verified with `ProofSource.PRIOR_MUTATION`.
14. `NOT_COMMITTED` requires a verified receipt and proof.
15. `OUTCOME_UNKNOWN` blocks every later dispatch.
16. Receipt and Evidence verification use the exact call id; raw EvidenceRefs are not verified evidence.
17. Exactly one native kernel and one Predicate engine exist; no legacy adapter, `CallResult`, `run_procedure`, `failure_routes`, `on_fail`/`on_unknown` or compat symbol exists.
18. Goal PASS is revision-sensitive; stale passes cannot succeed.
19. The effective action budget is `min(Host, Skill)`.
20. Only CPython 3.11 is accepted; every other interpreter fails before lowering.
21. The MAS fixture request, arguments, outputs, private artifact, NAS PDU Session Type mapping and states are reproducible.
22. The Fake Host fixture is not described as real E2E evidence.

### 17.5 Implementation-private type ownership (P2-06)

| Type | Owner | Lifetime | Visibility |
|---|---|---|---|
| `_PARSE_TOKEN`, `_VALIDATE_TOKEN`, `_LOWER_TOKEN`, `_REGISTER_TOKEN` | `ca_runtime_native.authoring` | process | module-private sentinel objects |
| `ParsedSkillModule.tree`, `ValidatedSkillModule.tree` | `ca_runtime_native.authoring` | artifact lifetime | private attribute; callers use validated views, never mutate |
| `_NodeTransfer`, `_NodeTerminal` | `ca_runtime_native.nodes` | Run | private returned values; never referenced by lowered code; consumed by the Node runner |
| `NodeExecutionContext` | `ca_runtime_native.nodes` | one Run | private; Skill source receives it as `ctx` |
| `ExecutionKernel`, `PredicateEngine`, `EvidenceBinding`, `Blocker` | `ca_runtime_native._kernel` / `ca_runtime_native._predicate` | one Run | private |
| `RegisteredCapture`, `RegisteredPredicateSite`, `LoweredCapture`, `LoweredPredicateSite`, `NodeCode`, `module_code`, `slot_table`, `lowered_tree_digest` | `ca_runtime_native.authoring` | artifact/registration lifetime | artifact metadata; carried by `LoweredSkillModule`/`RegisteredSkill`; read-only after registration |
| `RegistrySchemaResolver` | `ca_runtime_native.schema` | one contract | private; exposed only as the `SchemaResolver` protocol |
| `NodeRecord` | `ca_runtime_native.model` | Run/RunResult | public read-only record |
| `SkillValidationError` | `ca_runtime_native.authoring` | failure | public exception carrying `Diagnostic`s |
| Native model types (`Capability`, `Invocation`, `Receipt`, `MutationRecord`, `EvidenceRef`, `HostResult`, `ExecutionOutcome`, `RunResult`, enums) | `ca_runtime_native.model` | per value/Run | public protocol vocabulary; no dependency on `ca_runtime.model` |

## 18. Open items and explicit non-claims

This revision closes the design-level P1/P2 findings, but the following remain open and are NOT claimed complete:

1. **No implementation exists.** The native package, kernel, Predicate engine, source pipeline, validator, lowerer, image verifiers, Node runner, Schema resolver, `.pyi` generator and Fake Host are design targets. PR #16 remains documentation-only.
2. **No Fake Host acceptance pass is claimed.** The fixture-local request Schema, projection Schema, three Predicate binding Schemas, Predicate registry, Provider Host binding file, N1 artifact and fixture lock are not created by this revision. Section 13 fixes their IDs and behavior; implementation must materialize and hash-lock them before acceptance.
3. **No independent review of this revision yet.** Prior reviews are COMMENT reviews. This revision requires a new exact-head independent review (implementation feasibility, then cross-artifact integration) and the maintainer's decision; this document does not APPROVE or freeze itself.
4. **Phase A is not yet authorized.** The design closes the sequencing contradiction, but implementation still requires ADR 0004 acceptance and an explicit maintainer authorization. Phase B (ca-agent-next, YAML E2E, real Owner/Provider, OpenAMSM/5GC) remains separately gated.
5. **The existing YAML Runtime is out of scope and untouched.** It is not refactored, not used as a compatibility target and not a native test dependency. PR #15 is a separate prototype and is not a design dependency.
6. **No security isolation and no CPU/memory bound.** v0.1 executes trusted source only. AST restrictions and image verifiers do not replace an OS/process sandbox. A future untrusted-code or bounded-execution requirement needs a separate design.
7. **No real integration evidence.** The MAS Create fixture is a deterministic Fake Host authoring/runtime acceptance case, not real Owner/Provider/5GC or YAML E2E evidence.
8. **No merge/Ready/release/Tag.** PR #16 stays OPEN / Draft, ADR 0004 stays Proposed, and no design freeze is declared.
9. **Design-level residual risk.** The dominance analysis, the JSON Schema refinement checker and the two bytecode verifiers have equivalent implementations; the accept/reject behavior is pinned by §14.5, §14.6 and §14.2, but the implementer must still choose algorithms. The 3.11 opcode table is itself pinned by this design; a future interpreter minor needs a new design revision rather than an implementation switch.
10. **PR #15 remains untouched.** It is OPEN / Draft, non-normative for v0.1 and outside this design's dependency graph. This revision makes no claim about its future disposition.

The companion self-review record for this revision is committed at `docs/reviews/2026-12-09-python-native-v0.1-design-closure-self-review.md`. It is a self-assessment by the design author, not an independent review.
