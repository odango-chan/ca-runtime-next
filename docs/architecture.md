# CA Runtime Next — Architecture Baseline

- **Status:** working prototype implementation
- **Scope:** Python-native execution of an already selected and bound Skill Procedure
- **Non-goal:** Skill discovery, protocol integrations, production Host platform, or sandboxing

This document records the Runtime boundary and the current prototype API. Tests establish only the behavior they exercise; no production integration or security isolation is implied.

**Status note (2026-12-09):** this baseline describes the current `run_procedure` prototype and its tests. The proposed Python-native Runtime v0.1 in PR #16 / ADR 0004 (still OPEN / Draft, not accepted) is a **new, independent Runtime**, not a refactor or compatibility extension of this baseline. It will live in a separate `ca_runtime_native` package with its own model types, `HostPort` protocol, `ExecutionKernel` and `PredicateEngine`; it does not import `ca_runtime`, does not read YAML Skills or artifacts, and does not modify this code path, `main`, ADR 0001 or the guarantees described below. The v0.1 work is split into **Phase A** (independent Python-native implementation in this repository: native kernel and Predicate engine, AST pipeline, SchemaRegistry, Node Runtime, Fake Host and internal MAS Create acceptance) and **Phase B** (ca-agent-next integration, YAML E2E, real Owner/Provider/5GC). Phase A is gated only on design acceptance, ADR 0004 acceptance and explicit maintainer authorization; ca-agent-next #197 is **not** a prerequisite for Phase A. Phase B remains separately gated and authorized. Subsection 3.1 below records the boundary between the current baseline and the proposed native Runtime; this baseline itself does not change.

## 1. Design goals

- Use ordinary Python syntax for Procedure authoring and execution.
- Keep the authoring surface small: a bound Skill Contract and the core decorators `@procedure`, `@node`, and `@check`.
- Use Python function calls and normal control flow as the executed path; do not require authors to maintain a separate graph description.
- Keep Runtime core small and local-first.
- Enforce stage, Capability-call and Outcome rules on the path actually executed.
- Keep Host, Provider, transport, codec, ingress and domain-specific implementations outside Runtime core.
- Use a familiar Agent Skill directory layout so `SKILL.md` remains useful to other LLM/Agent environments.

## 2. Skill package layout

~~~text
my-skill/
├── SKILL.md
├── scripts/
│   ├── when.py
│   ├── contract.py
│   ├── procedure.py
│   ├── tools/       # optional Skill-local tools
│   └── lib/         # optional Skill-local helpers
├── tests/           # optional; expected for executable Skills
│   ├── conftest.py
│   ├── test_procedure.py
│   └── fixtures/
├── evals/           # optional LLM/behavioral evaluations
│   └── ...
├── references/
└── assets/
~~~

`SKILL.md` and explicitly referenced resources are the general Agent entry points. The Skill ID is the `name` field in `SKILL.md` frontmatter; it must be present and unique among installed Skills. A missing or duplicate ID is `BINDING_ERROR`. `ca run` reads the same ID from the explicitly targeted Skill; IDs are never derived from directory names. The three Python entry modules are consumed by CA tooling. `@check` is a core authoring decorator, not a separate Runtime entry point; check functions are not a separate entry module: define them in `procedure.py` or import them from an optional helper module. Optional `scripts/tools/` and `scripts/lib/` hold Skill-local helpers under the same purity rules as Procedure. `checks.py` is optional and has no special loader convention.

### 2.1 Selection boundary

Skill selection and ingress validation are outside Runtime. A Host/Resolver may evaluate a Skill's `when.py`, validate a request against the appropriate shared Schema, and select exactly one Skill. It then supplies Runtime with the already selected Skill, a typed Invocation, an opaque subject reference, a bound Contract and canonical Capability references. Runtime does not load `when.py`, interpret event names, decode protocols, or choose among Skills.

### 2.2 Thin Skill contract

The selected Skill provides a Host-bindable `SkillContract(event_type: str, request_schema: type | None, capabilities: tuple[Capability, ...], goal_checks: tuple[Check, ...], max_actions: int | None)`. A simple Skill may export a static `CONTRACT`; a Skill whose event type and canonical Capability objects are Host-bound may instead export a `build_contract(...)` factory. The Host supplies the validated event type and exact canonical Capability objects to that factory; the Skill must not manufacture or substitute Capability identities. The request schema is the shared request type registered for the event type. The Host checks that the resulting contract agrees with the validated event type and schema before starting a Run. A mismatch, unavailable binding or noncanonical reference is `BINDING_ERROR`. The Host supplies a positive action budget in the validated Invocation; Runtime applies the Skill's optional positive `max_actions` ceiling and passes the effective minimum to HostPort. Skill context for this Demo is the typed input and Runtime-managed Invocation. No separate context schema is needed.

~~~python
# scripts/contract.py
from ca_runtime import SkillContract
from demo_owner.capabilities import PREPARE_WORK_ITEM, READ_WORK_ITEM
from demo_requests import StartWorkItemRequest

CONTRACT = SkillContract(
    event_type="work_item.start",
    request_schema=StartWorkItemRequest,
    capabilities=(PREPARE_WORK_ITEM, READ_WORK_ITEM),
    max_actions=16,
)
~~~

The example package names illustrate intended imports. A canonical Capability is an immutable reference exported by its installed Owner/Provider package. The Host binds each trusted export to exactly one Callable and rejects a second Capability for that same Callable. It checks object identity against that export, including when a Procedure uses the reference. Identity, Callable ID, argument/result schemas, mutation classification, Outcome, Evidence and Receipt contracts belong to the Owner/Provider. A Skill cannot declare substitute objects, string IDs, duplicate Capability contracts or internal Nodes as dependencies. There is no separate Capability Catalog.

### 2.3 Procedure, Nodes and exceptions

The Procedure module must register exactly one module-level `@procedure` entry `(ctx: ExecutionContext) -> ExecutionOutcome`. Missing or multiple entries and duplicate Node registrations fail binding. Only module-level functions in the Procedure module may register as `@node`. A function decorated with `@check` is a Check callable, not a Node or Procedure entry; it accepts explicit facts and returns a `Verdict`. Check functions may be defined in `procedure.py` or imported from an optional helper module. Ordinary helper functions remain available for pure computation. Node calls can repeat in bounded loops or call another registered Node. Recursive activation of a Node already on the call stack is rejected.

A `nodeId` is the tuple of Skill ID, Procedure qualified name and Node qualified name. At Node entry the Runtime allocates a strictly increasing, Invocation-wide index starting at 1. The record key is `(invocationId, nodeId, index)`; each record includes the parent index (if any), entry and exit status, and Skill/code version. Separate runs have separate Invocation IDs. Renaming changes the logical identity.

A Node returns ordinary data to its caller, including a context-minted Outcome if the caller will propagate it. Only the Procedure returns a terminal Outcome minted by its current context. An invalid Procedure return or uncaught exception terminates the Run and closes active Node records. Default terminal mappings are `FAILED` for known local errors, `UNRESOLVED` for unknown required checks or Mutations, and `SAFE_STOPPED` for known denials. A source Node may explicitly preserve its CA-SL terminal route through the stage APIs; that route changes only the terminal RunStatus and never rewrites an underlying `OUTCOME_UNKNOWN` MutationRecord. Such a route cannot make an unknown effect a success or authorize a retry. A known committed Mutation retains its commit state and Receipt even if later Python code fails. Host must classify a call as definitely unsent with `dispatched=False`, or provide the Mutation proof required after possible submission; an omitted dispatch flag is conservative. Catching a Python exception does not clear a Runtime-recorded blocking result.

`@check` is a lightweight marker on a callable; it does not execute the function or create a registration file. `ctx.precondition()` and `ctx.postcondition()` accept only callables marked with `@check`. Passing an unmarked callable, or one marked with `@node` or `@procedure`, is invalid Check use: the stage API records `INVALID_CHECK_CALLABLE`, terminates the Run as `FAILED`, and emits a diagnostic (exit 1). The three core decorators are mutually exclusive; a callable carrying more than one decorator marker fails binding with `BINDING_ERROR` before a Run starts. Calling a `@check` function directly is ordinary Python evaluation and does not record a Runtime Check Verdict. There is no registry or `checks.py` directory scan. The marker does not prove purity or sandbox Python; purity remains an authoring constraint on trusted code, checked by review and focused tests. By default, a Check that raises is recorded as `Verdict.UNKNOWN` with `CHECK_EXCEPTION` and makes the Run `UNRESOLVED` (exit 3); a source route may choose another non-success terminal status without changing the unknown Verdict. A Check that returns `bool`, `None`, or any other non-`Verdict` value is an invalid result (`INVALID_CHECK_RESULT`) and makes the Run `FAILED` with a diagnostic (exit 1). By default, `Verdict.FAIL` makes the Run `FAILED` and `Verdict.UNKNOWN` makes it `UNRESOLVED`; explicit `on_fail` / `on_unknown` routes preserve the source Node's declared terminal behavior. Only `Verdict.PASS` continues.

The [README example](../README.md#procedure-example) illustrates these target interfaces.

### 2.4 Skill-local tests and evaluations

An executable Skill should keep its deterministic tests in its own optional `tests/` directory. Tests are ordinary pytest functions and may use fixtures, parametrization and an optional `@pytest.mark.case_id("EX-001")` marker to preserve a Case ID. A Case is a test function plus its assertions and evidence; CA does not define a Case DSL, Case compiler or separate Case runner. Test data belongs under `tests/fixtures/`.

An optional `evals/` directory is reserved for LLM/behavioral evaluations such as instruction following, Skill selection and response quality. It is not the place for deterministic Runtime contract tests, and this prototype does not define a new eval schema or require an eval runner.

These are development conventions, not additional Agent Skill entry points. Runtime must not discover, import, scan or execute `tests/` or `evals/`. Pytest is an external development/test dependency, never a Runtime dependency. Runtime implementation tests remain in the Runtime repository's top-level `tests/`; Skill-local tests validate that Skill through the public Runtime interface where they exercise Runtime behavior.

Keep `tests/` and `evals/` in a Skill source repository/source package for reproducibility. A production Runtime bundle may exclude them as development-only assets; the Skill's `SKILL.md`, runtime scripts and explicitly referenced runtime resources remain the installed content. Excluding tests/evals must not rewrite the Skill source package.

Test results must retain their actual evidence scope:

- Pure helper/unit tests establish only the helper behavior they exercise.
- A test using a Mock Owner but the real Runtime path establishes Runtime behavior against that fixture; it does not establish real Owner integration.
- A real Owner/Provider integration test establishes only the integration it actually exercises.
- An end-to-end test establishes the connected ingress-to-response path it actually executes.

A pytest PASS means only that the test assertions passed in that test environment. It does not itself mean a CA Run returned `SUCCEEDED`, prove business success without checking the Run's Outcome/Postcondition, or promote Mock Owner evidence to real integration or end-to-end evidence.

## 3. Runtime components and Host port

The call chain is `Procedure → ExecutionContext → HostPort → Provider/Owner`. Runtime loads the bound Procedure, checks Capability membership and the Skill action ceiling, orchestrates stages, validates `@check` results, and records the actual path. Host validates Invocation and bindings, owns authorization, the effective action-budget ledger (including Host-owned Reconcile READs), Evidence and Receipt verification, reconciliation, and the external response or delivery. Provider implements the Callable. Owner attests facts and resolves Mutation status. Network transport, protocol codecs and ingress remain separate adapters outside Runtime.

~~~python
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

`HostResult` is the Host-validated response for one call: `status`, `output`, raw `evidence` descriptors (`tuple[EvidenceRef, ...]` returned for that exact call), a current `mutation` or `prior_mutation` proof, a diagnostic `reason`, and `dispatched` accounting. Returned `EvidenceRef` descriptors are **not** verified evidence: Runtime verification through `HostPort.verify_evidence` is what produces a `VerifiedEvidence` record in the proposed v0.1 design (and is the lazy verification step in the current Runtime). Authorization, Provider dispatch, deduplication and Reconcile remain internal Host responsibilities; they are not separate methods exposed to the Skill Runtime.

`Authorization` is an opaque Host-issued grant bound to the Invocation, Capability and validated arguments for one call. A denied request is recorded as `DENIED` without dispatch; the Host result marks this as pre-dispatch so Runtime does not consume a Skill action. Host consumes the grant, enforces the Mutation guard and effective action budget, validates Provider results, and checks Receipt/Evidence binding before exposing a result. Host-owned Reconcile READs consume the same effective budget and are tracked in the Host ledger. The authoring API does not expose HostPort to Skill code. All governed reads and mutations use this route. Any external side effect initiated by Skill code must be represented by a declared Capability and invoked through HostPort. Runtime exposes no direct network, filesystem or subprocess API, but the current Python process is not sandboxed; this is an authoring constraint, not an enforced security boundary. Runtime counts Skill-originated dispatches; Host remains authoritative for the total including internal Reconcile actions.

### 3.1 Independent Python-native Runtime v0.1 (separate, not integrated)

The proposed Python-native Runtime v0.1 is a **new and independent Runtime**, not a refactor of the current `ExecutionContext`. It will be implemented in a separate `ca_runtime_native` package and does not share code, state or tests with this baseline.

- **Own execution kernel.** The native Runtime has exactly one `ExecutionKernel` and one `PredicateEngine` for its own Node authoring surface. Its kernel owns call identity, dispatch, current/prior mutation state, Receipt/Commit Proof verification, Evidence verification, goal revision, action budget, blocker priority, Goal gate and terminal outcome. There is no shared-kernel extraction, no adapter into `ExecutionContext`, no `CallPlan` with legacy-compatible fields and no legacy-vs-Node conformance requirement.
- **Own model and Host protocol.** The native package defines its own value types (`Capability`, `Invocation`, `Receipt`, `MutationRecord`, `EvidenceRef`, `HostResult`, `ExecutionOutcome`, `RunResult`, status enums) and its own `HostPort` protocol (design Section 9.1.1). It imports nothing from `ca_runtime`. Host ownership of authorization, dispatch accounting, Owner proof, Receipt and Reconcile is unchanged in substance.
- **Own authoring surface.** Top-level `@node` functions, AST-derived `ctx.use()` result capture, canonical Predicate references, inferred unique entry, `ctx.next()` lowered to private `ctx` methods returning return-tokens, and a single-Mapping `PredicateEvaluator`. The authoring imports target `ca_runtime_native`. No `@procedure`, no `@check`, no `bind=`, no imported-module entry and no dual syntax.
- **Artifact boundary.** The native Runtime consumes only its own `SkillSource -> Parsed -> Validated -> Lowered -> Registered` artifacts. It does not consume YAML Skills, YAML artifacts, Compiler `/2` artifacts or earlier `procedure.py` contracts, and it does not provide a migration or compatibility path.
- **Evidence accounting.** Host-returned `EvidenceRef` descriptors are raw per-call references; `VerifiedEvidence` is produced lazily only when a Predicate Evidence slot is bound. The MAS Create fixture expects 15 raw descriptors and 2 verified records.
- **Schema boundary.** JSON Schema 2020-12 with a registry-only `$ref` boundary; inline nested schemas are `SchemaLocation(root, pointer)` rather than invented `SchemaRef`s; fixture schemas may only be proven refinements, including the schema-valued `additionalProperties` case.
- **Interpreter pin.** v0.1 supports exactly CPython 3.11 and verifies module images and Node code images against that version's instruction set. The first exact-tag check happens before parsing and is re-checked at every pipeline stage; a different interpreter fails `INTERPRETER_MISMATCH`.
- **Phase boundary.** Phase A is independent of ca-agent-next #197, YAML E2E and real Owner/Provider/5GC; Phase B is separately authorized. The existing YAML Runtime and its test suite remain unchanged and are only a non-modification guard for `main`.

Until ADR 0004 is accepted and Phase A is authorized, this subsection is a design target only. The current baseline described in Sections 2-5 remains authoritative for the implemented Runtime.

## 4. Four execution stages

| Context method | Return | Runtime behavior |
|---|---|---|
| `precondition(check: Check, *, on_fail=None, on_unknown=None, **facts)` | `Verdict` | Evaluate a pure `@check` readiness function. Optional terminal routes preserve the source Precondition's FAIL / UNKNOWN outcomes. |
| `operation(capability, *, failure_routes=None, **args)` | `CallResult` | Invoke a declared MUTATION Capability through HostPort, recording call outcome, commit state and Receipt. |
| `observe(capability, *, failure_routes=None, **args)` | `CallResult` | Invoke a declared READ Capability through HostPort. Obtain facts and raw `EvidenceRef` descriptors for checks; the Runtime verifies the exact evidence a check consumes. |
| `postcondition(check: Check, *, observation=None, evidence=None, goal=True, on_fail=None, on_unknown=None)` | `Verdict` | Evaluate a pure `@check` against either the latest Observation or named, Host-verified outputs from one or more calls in this Run. |

A Check is a callable marked with `@check`; it returns `Verdict.PASS`, `Verdict.FAIL` or `Verdict.UNKNOWN` (not `bool`). Host validates any Evidence required by the Owner's fact contract for source, scope and freshness. The default terminal mapping is `FAIL → FAILED` and `UNKNOWN → UNRESOLVED`; a Skill may preserve a source Node's explicit terminal route with `on_fail` / `on_unknown` on Precondition and Postcondition. For an external call, `failure_routes` may map only `NOT_COMMITTED`, `FAILED`, `OUTCOME_UNKNOWN` and `DENIED` to a non-success `RunStatus`. The Runtime derives `NOT_COMMITTED` from the verified Mutation record, not from an author-supplied status string. Unspecified outcomes use the conservative Runtime defaults. Invalid Check bindings, invalid route declarations, missing or malformed Mutation/Receipt proofs, invalid Host statuses and invalid Host dispatch accounting are protocol failures and cannot be softened by a Skill route. A Postcondition may use the latest successful Observation, or a named evidence map such as `evidence={"applied": (applied_result, "work_item.prepared"), "parsed": (parsed_result, "work_item.state")}`. For an evidence map, Runtime resolves each exact CallResult from the current Run and asks Host to verify the requested guarantee; the Check receives the corresponding output values by keyword. Missing, stale, foreign or unverified facts yield `UNKNOWN` before Check evaluation. A successful Observation still advances the observation epoch and invalidates earlier goal passes. A later Operation also invalidates earlier goal passes; a final evidence-map Postcondition can re-establish the declared goal checks against verified outputs from earlier calls in the same Run. A raised Check exception is recorded as `UNKNOWN` (`CHECK_EXCEPTION`); a non-`Verdict` return is an invalid Check result (`INVALID_CHECK_RESULT`), not `UNKNOWN`.

Nodes may use only the stages they need. To return `SUCCEEDED`, every declared `goal_check` must have a current `PASS` from the latest goal-verification phase, and no later Operation or successful Observation may occur before termination. An Operation or successful Observation invalidates earlier goal passes. A Procedure may re-evaluate goals after the final Operation using either the latest Observation or named, Host-verified call evidence from the same Run. `ctx.succeed()` and Procedure termination both enforce this gate. A blocked, failed or uncertain required stage precludes success. Operation success, `COMMITTED` or a Node return value alone cannot satisfy the gate.

The Procedure can return `ctx.fail(reason: str)` for known failure, `ctx.unknown(reason: str)` for unresolved facts or effects, or `ctx.stop()` to propagate the recorded blocking stage result. All return `ExecutionOutcome`. Default terminal mappings are `DENIED → SAFE_STOPPED`, known call / Check `FAIL → FAILED`, and Check `UNKNOWN` / uncertain mutation `OUTCOME_UNKNOWN → UNRESOLVED`. A source Node may override a call result with `failure_routes` or a Check result with `on_fail` / `on_unknown`; every override must remain non-success and is recorded as the Node's terminal RunStatus. These routes never rewrite the underlying `MutationRecord`: an `OUTCOME_UNKNOWN` mutation remains unknown, cannot satisfy a Goal, and is not safe to retry. In particular, a source route of `OUTCOME_UNKNOWN → SAFE_STOPPED` means only that the Procedure stops with that declared terminal status; it does not prove that the external effect was absent or resolved. Host reconciliation and the original Receipt remain authoritative. Invalid bindings, invalid route declarations, missing or malformed Mutation/Receipt proofs, invalid Host statuses and invalid Host dispatch accounting cannot be softened by a Skill route. To return `SUCCEEDED`, every declared `goal_check` must have a current `PASS` from the latest goal-verification phase, with no later Operation or successful Observation. An incomplete goal yields `INCOMPLETE_GOAL_CHECKS`; a previously passing goal invalidated by a later stage yields `STALE_GOAL_CHECK`. Calling `ctx.stop()` without a recorded blocker is an invalid termination.

## 5. Outcome, Evidence, Receipt, Reconcile and action budget

### 5.1 Action budget

The Host supplies a positive per-Invocation action budget. The Skill may declare an optional positive `limits.maxActions`, represented by `SkillContract.max_actions`. Runtime applies the effective ceiling `min(host_budget, skill_max_actions)` (or the Host budget when the Skill has no ceiling) and passes that effective value to HostPort. Before dispatching another Skill action, Runtime refuses with `ACTION_BUDGET_EXCEEDED` when its Skill-originated action count has reached the ceiling.

Each actually dispatched Skill Operation or Observation consumes one action. A Host result explicitly marked `dispatched=False` means that no requested external action was dispatched (for example, a pre-dispatch refusal or dedupe resolution), so Runtime refunds the provisional Skill-action count; an omitted/unknown dispatch flag is counted conservatively. Any Host-owned Reconcile READ used to reach that result still consumes the same effective budget and is counted in the Host's authoritative ledger rather than Runtime's `RunResult.actions_used`. The Host must reserve/check that shared budget before every Owner or Provider dispatch, including internal Reconcile.

| Type | Minimal fields and meaning |
|---|---|
| `Verdict` | Enum `PASS / FAIL / UNKNOWN`. The result of evaluating a check. |
| `ExecutionOutcome` | `status`, optional `reason`, and `mutations: tuple[MutationRecord, ...]`, empty when no effect was submitted. Call statuses are `OK / FAILED / DENIED / OUTCOME_UNKNOWN`. A dispatched Mutation can report `OK` only with verified `COMMITTED`. Run statuses are `SUCCEEDED / FAILED / SAFE_STOPPED / UNRESOLVED`. |
| `MutationRecord` | `commit_state: CommitState` and `receipt: Receipt`. Each Mutation call records its own entry and the Run retains all entries. |
| `CommitState` | `COMMITTED / NOT_COMMITTED / OUTCOME_UNKNOWN`. Independent of the business verdict. Every dispatched Mutation records a state and Receipt. |
| `Evidence` | `ref`, `source`, `owner_id`, `scope` (Invocation, Capability and subject), and `observed_at` with a Host-checked freshness bound. Host or Owner produces or validates the record. |
| `Receipt` | `ref`, `original_invocation_id`, `owner_id`, `capability_id`, `mutation_key`, and optional `retry_of_receipt_ref`. The key identifies the logical effect across attempts; the optional field links a newly authorized retry to the earlier Receipt. |

Host allocates a correlation Receipt before dispatch and binds it to the Owner's result or reconciliation handle when available. A dispatched Mutation must return a valid commit-state proof and Receipt. A missing response, missing proof, or invalid Receipt after possible submission records `OUTCOME_UNKNOWN` against that original correlation Receipt, even when the call-level status is `FAILED`. A failure may be treated as a known pre-dispatch failure without a Mutation record only when Host explicitly sets `dispatched=False`; an omitted flag is conservative and therefore cannot establish that no effect occurred. A known pre-dispatch denial has no dispatched Mutation, and `DENIED` combined with `dispatched=True` is invalid Host accounting. Neither a transport error nor a malformed response proves `NOT_COMMITTED`.

Every Owner operation contract for a Mutation Capability declares `mutation_key_fields: tuple[str, ...]`: a non-empty, duplicate-free list of top-level argument names that identify the logical effect. Host validates arguments against the declared schema and materializes its defaults before deriving the key. Mutation request schemas reject undeclared extra properties. Host projects only `mutation_key_fields`; every projected value must be JSON-compatible or binding fails with `BINDING_ERROR`. The Owner guarantees that accepted arguments omitted from this projection do not change the logical effect. Thus an omitted field with a schema default and that same field supplied explicitly produce the same key; `null` remains distinct from a non-null value. Host canonicalizes the projected JSON object with RFC 8785 JSON Canonicalization Scheme (JCS). The deduplication identity is `(host_session_id, owner_id, capability_id, JCS_projection)`; array order is significant and object-key order is canonicalized. A missing or invalid key-field declaration is `BINDING_ERROR`.

Before submission, Host reserves this identity. A duplicate attempt is never dispatched:

- Existing `PENDING`: return `OUTCOME_UNKNOWN` with `MUTATION_PENDING`; the Run is `UNRESOLVED` (exit 3) and references the original Receipt.
- Existing `COMMITTED`: return `FAILED` with `DUPLICATE_MUTATION`; the Run is `FAILED` (exit 1) and references the original Receipt.
- Existing `OUTCOME_UNKNOWN`: return `OUTCOME_UNKNOWN` with `MUTATION_OUTCOME_UNKNOWN`; the Run is `UNRESOLVED` (exit 3) and references the original Receipt.
- Existing `NOT_COMMITTED`: do not dispatch unless the caller explicitly requests a retry; without one, return `FAILED` with `RETRY_REQUIRED` (exit 1).

On an uncertain call, Host may first reconcile using the original Receipt under the appropriate authorization. If Host cannot resolve it before emitting the call result, the Run terminates as `UNRESOLVED` and later reconciliation updates the Host record without rewriting the completed Run. Reconcile has three results:

- `COMMITTED` records the existing effect and keeps duplicate submission blocked. If resolved before the call result, the Host may report `OK` with that verified state and the current Run proceeds via Observation/Postcondition.
- `NOT_COMMITTED` removes the ambiguity but does not trigger a retry. The caller must submit a new Invocation with `retry_of_receipt_ref` set to the original Receipt reference. The CLI spelling is `--retry-of-receipt <receipt-ref>` for both `ca run` and `ca dispatch`; non-CLI ingress supplies the same field as Host Invocation metadata, not as Skill request input. Host verifies that the referenced Receipt is reconciled `NOT_COMMITTED`, that the new Mutation has the same Owner, Capability and canonical key, and obtains fresh authorization. Only then does it allocate a new Receipt with a new reference and `retry_of_receipt_ref` pointing to the original Receipt before dispatch. The retry reference is matched against the first Mutation call in the new Invocation. If that call has a different Owner, Capability or canonical key, it is rejected as `RETRY_TARGET_MISMATCH` before dispatch. If execution terminates before reaching a Mutation, the reference remains unused and no retry occurs. A matching call consumes the reference exactly once and creates the linked new Receipt.
- `OUTCOME_UNKNOWN`, an unavailable Owner or an unverifiable reply leaves the key blocked and the Run `UNRESOLVED`.

No automatic retry is implied. A new Invocation without the explicit retry reference does not clear an unresolved or `NOT_COMMITTED` key. The Demo must exercise the guard across Invocations within a single Host session. The guard is scoped to one Host session; cross-process retry and crash recovery are outside the Demo. Acceptance tests must verify that an eligible retry creates a new Receipt linked to the original and that the original Receipt remains unchanged.

## 6. Integration boundaries

| Concern | Owner | Runtime responsibility |
|---|---|---|
| Skill selection and ingress validation | Host / Resolver | None; Runtime receives a bound Skill and validated Invocation |
| Capability identity and contract | Owner / Provider | Hold an opaque canonical reference and invoke it through HostPort |
| Authorization and external dispatch | Host | Runtime calls HostPort; it does not access external systems directly through a Runtime API |
| Network transport | Host / Provider adapter | No transport implementation in Runtime |
| Protocol codecs | Provider / codec adapter | No protocol-specific decoding or encoding in Runtime |
| Asynchronous event correlation | Host / Provider integration | No callback kinds, session scopes or protocol transaction logic in Runtime |

Runtime core is domain- and protocol-agnostic. It does not implement network transports, codecs, ingress handlers, persistence adapters or domain-specific providers. A transport timeout after a possible Mutation dispatch is interpreted through the generic HostResult, CommitState and Receipt contract; Runtime does not infer adapter-specific meaning. The Host owns authentication, callback correlation, response delivery and reconciliation. If a future generic suspend/resume API is required, it must be designed independently of any protocol or application event taxonomy.

## 7. CLI boundary

The Runtime currently exposes a Python API (`run_procedure`) rather than a command-line interface. A future `ca run` command may load one explicitly selected Skill, bind its Contract and invoke the Runtime. Skill discovery, multi-Skill selection, ingress validation and `when.py` evaluation remain external adapter responsibilities. CLI behavior is not implemented or claimed by this repository.

## 8. Demo scope and explicit non-goals

The first prototype should demonstrate a real local execution path with a small CLI, basic structured records, focused tests, and one vertical example. Use an in-memory Owner/Provider only in tests to exercise commit states and Receipt reconciliation through the real Runtime path.

Do not proactively implement:

- HA, clustering, distributed scheduling, or a distributed control plane;
- a production metrics/observability/distributed-tracing stack;
- multi-tenancy or complex RBAC administration;
- a plugin marketplace or elaborate dynamic discovery;
- configuration center or deployment management;
- generalized retry/compensation orchestration;
- abstractions without a current Demo use case;
- Skill Studio;
- a custom Compiler, AST frontend, or static Graph IR in the current baseline. The proposed ADR 0004 v0.1 design would add a validated source AST pipeline to a separate, independent Runtime if accepted; it is not part of the current prototype and does not change this baseline;
- a LangGraph dependency;
- YAML Procedure support or CA-SL YAML migration/compatibility.

These non-goals do not relax the semantic requirements in Sections 4 and 5.

## 9. Trust model

Trusted Skill entry modules and their imports must be side-effect-free at load time. At execution, Skill code and local helpers may use only pure computation on explicit inputs and the documented Runtime API. Direct filesystem reads or writes, network, subprocesses, ambient clock and randomness, and mutable global state are outside the authoring contract. Route required external facts and effects through an authorized Host Capability. Review and focused tests check this convention. Python code runs with process privileges, without a sandbox or a static proof of conformance, determinism, or path coverage.

## 10. Relationship to CA-SL 1.6.0 and ca-agent-next

- Existing CA-SL 1.6.0 YAML semantics are unchanged.
- The Python prototype uses dynamic, observed control flow. It is not equivalent to the CA-SL 1.6.0 static DAG, its explicit routes or its static validation guarantees. Selection also differs in Host schema registration and the handling of zero or multiple matches.
- No YAML compatibility layer is in scope.
- The proposed Python-native Runtime v0.1 is a separate Runtime in a separate package; it does not consume YAML or `procedure.py` artifacts and does not extend or adapt this YAML baseline.
- `ca-runtime-next` is an independent prototype repository for now.
- The Python-native Runtime v0.1 in PR #16 / ADR 0004 is a documentation candidate only. It does not change this baseline, the current `run_procedure` API, or any YAML E2E obligation until it is independently accepted and separately implemented. It is a new, independent Runtime with its own kernel, its own model and its own Host protocol; no legacy adapter or compatibility layer is part of it. Its Phase A is independent of ca-agent-next #197; Phase B (ca-agent-next integration, YAML E2E, real Owner/Provider/5GC) remains separately gated and is not authorized by this document.
- After the design and a runnable vertical slice are validated, its stable decisions can be incorporated into `ca-agent-next`, the central CA design/governance/integration repository. This future integration is not part of the current prototype baseline.
