# CA Runtime Next — Architecture Baseline

- **Status:** prototype design baseline
- **Scope:** Python-native Skill selection and governed dynamic execution
- **Non-goal:** production-grade Runtime platform

This document records the intended first prototype architecture. It is not evidence that the described APIs or adapters are already implemented.

## 1. Design goals

- Use ordinary Python for Skill selection and Procedure authoring.
- Keep the authoring surface small: `when()`, a declarative Skill contract, and the three core decorators `@procedure`, `@node`, and `@check`.
- Use Python function calls and normal control flow as the executed path; do not require authors to maintain a separate graph description.
- Keep Runtime core small and local-first.
- Enforce the stage, authorization and outcome rules on the path actually executed.
- Keep protocol-specific implementations outside the Runtime core.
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
│   ├── test_transfer.py
│   └── fixtures/
├── evals/           # optional LLM/behavioral evaluations
│   └── ...
├── references/
└── assets/
~~~

`SKILL.md` and explicitly referenced resources are the general Agent entry points. The Skill ID is the `name` field in `SKILL.md` frontmatter; it must be present and unique among installed Skills. A missing or duplicate ID is `BINDING_ERROR`. `ca run` reads the same ID from the explicitly targeted Skill; IDs are never derived from directory names. The three Python entry modules are consumed by CA tooling. `@check` is a core authoring decorator, not a separate Runtime entry point; check functions are not a separate entry module: define them in `procedure.py` or import them from an optional helper module. Optional `scripts/tools/` and `scripts/lib/` hold Skill-local helpers under the same purity rules as Procedure. `checks.py` is optional and has no special loader convention.

### 2.1 Selection and input validation

The Host maps an authenticated ingress Invocation to a read-only `SelectionEvent(type: str, input: TypedRequest | None)`. The Host maps the ingress route to a registered, nonempty event type and validates the request against that type's shared request schema before calling the Resolver. The Demo declares one schema per event type in Host configuration so selection can use typed input without loading a Skill's Contract or Provider. For `file_transfer.start`, input requires a nonempty string `file_id`. The form with no input is allowed only for an event type configured without a request schema. Reject unregistered types, unexpected fields, missing or null required input, and invalid field values as `INVALID_REQUEST`. For an input-free type, missing and null input both project to `None`. Identity, credentials, raw headers and internal Invocation state stay with the Host.

~~~python
def when(event) -> bool:
    return event.type == "file_transfer.start" and event.input is not None
~~~

The Resolver evaluates only the installed candidates' independent `when.py` modules. Each must export a callable named `when` and return an actual `bool`. A missing entry, import error, exception or other return type aborts selection as `SELECTION_ERROR`, even if another candidate matched. After all candidates were evaluated successfully, zero matches returns `NO_SKILL_MATCHED`, two or more returns `AMBIGUOUS_SKILL_MATCH`, and one proceeds to binding. Selection errors create no Run. Selection imports must not reach the Contract, Procedure, Provider, Codec or Tool modules, and `when()` may use only its event and pure helpers. The prototype uses no priority, semantic fallback or LLM disambiguation. This is a Python prototype selection protocol, including its Host-level schema and match policies.

### 2.2 Thin Skill contract

The selected Skill provides a Host-bindable `SkillContract(event_type: str, request_schema: type | None, capabilities: tuple[Capability, ...], goal_checks: tuple[Check, ...], max_actions: int | None)`. A simple Skill may export a static `CONTRACT`; a Skill whose event type and canonical Capability objects are Host-bound may instead export a `build_contract(...)` factory. The Host supplies the validated event type and exact canonical Capability objects to that factory; the Skill must not manufacture or substitute Capability identities. The request schema is the shared request type registered for the event type. The Host checks that the resulting contract agrees with the validated event type and schema before starting a Run. A mismatch, unavailable binding or noncanonical reference is `BINDING_ERROR`. The Host supplies a positive action budget in the validated Invocation; Runtime applies the Skill's optional positive `max_actions` ceiling and passes the effective minimum to HostPort. Skill context for this Demo is the typed input and Runtime-managed Invocation. No separate context schema is needed.

~~~python
# scripts/contract.py
from ca_runtime import SkillContract
from demo_owner.capabilities import PREPARE_TRANSFER, READ_TRANSFER
from demo_requests import StartTransferRequest

CONTRACT = SkillContract(
    event_type="file_transfer.start",
    request_schema=StartTransferRequest,
    capabilities=(PREPARE_TRANSFER, READ_TRANSFER),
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

An executable Skill should keep its deterministic tests in its own optional `tests/` directory. Tests are ordinary pytest functions and may use fixtures, parametrization and an optional `@pytest.mark.case_id("FT-001")` marker to preserve a Case ID. A Case is a test function plus its assertions and evidence; CA does not define a Case DSL, Case compiler or separate Case runner. Test data belongs under `tests/fixtures/`.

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

The call chain is `Procedure → ExecutionContext → HostPort → Provider/Owner`. Runtime loads the bound Procedure, checks Capability membership and the Skill action ceiling, orchestrates stages, validates `@check` results, and records the actual path. Host validates Invocation and bindings, owns authorization, the effective action-budget ledger (including Host-owned Reconcile READs), Evidence and Receipt verification, reconciliation, and the external response or delivery. Provider implements the Callable. Owner attests facts and resolves Mutation status. Transport, SBI, Codec and Ingress remain separate adapters.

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

`HostResult` is the Host-validated response for one call: `status`, `output`, verified `evidence`, a current `mutation` or `prior_mutation` proof, a diagnostic `reason`, and `dispatched` accounting. Authorization, Provider dispatch, deduplication and Reconcile remain internal Host responsibilities; they are not separate methods exposed to the Skill Runtime.

`Authorization` is an opaque Host-issued grant bound to the Invocation, Capability and validated arguments for one call. A denied request is recorded as `DENIED` without dispatch; the Host result marks this as pre-dispatch so Runtime does not consume a Skill action. Host consumes the grant, enforces the Mutation guard and effective action budget, validates Provider results, and checks Receipt/Evidence binding before exposing a result. Host-owned Reconcile READs consume the same effective budget and are tracked in the Host ledger. The authoring API does not expose HostPort to Skill code. All governed reads and mutations use this route. Any external side effect initiated by Skill code must be represented by a declared Capability and invoked through HostPort; there is no direct network, filesystem or subprocess escape hatch. Runtime counts Skill-originated dispatches; Host remains authoritative for the total including internal Reconcile actions.

## 4. Four execution stages

| Context method | Return | Runtime behavior |
|---|---|---|
| `precondition(check: Check, *, on_fail=None, on_unknown=None, **facts)` | `Verdict` | Evaluate a pure `@check` readiness function. Optional terminal routes preserve the source Precondition's FAIL / UNKNOWN outcomes. |
| `operation(capability, *, failure_routes=None, **args)` | `CallResult` | Invoke a declared MUTATION Capability through HostPort, recording call outcome, commit state and Receipt. |
| `observe(capability, *, failure_routes=None, **args)` | `CallResult` | Invoke a declared READ Capability through HostPort. Obtain facts and verified Evidence for checks. |
| `postcondition(check: Check, *, observation=None, evidence=None, goal=True, on_fail=None, on_unknown=None)` | `Verdict` | Evaluate a pure `@check` against either the latest Observation or named, Host-verified outputs from one or more calls in this Run. |

A Check is a callable marked with `@check`; it returns `Verdict.PASS`, `Verdict.FAIL` or `Verdict.UNKNOWN` (not `bool`). Host validates any Evidence required by the Owner's fact contract for source, scope and freshness. The default terminal mapping is `FAIL → FAILED` and `UNKNOWN → UNRESOLVED`; a Skill may preserve a source Node's explicit terminal route with `on_fail` / `on_unknown` on Precondition and Postcondition. For an external call, `failure_routes` may map only `NOT_COMMITTED`, `FAILED`, `OUTCOME_UNKNOWN` and `DENIED` to a non-success `RunStatus`. The Runtime derives `NOT_COMMITTED` from the verified Mutation record, not from an author-supplied status string. Unspecified outcomes use the conservative Runtime defaults. Invalid Check bindings, invalid route declarations, missing or malformed Mutation/Receipt proofs, invalid Host statuses and invalid Host dispatch accounting are protocol failures and cannot be softened by a Skill route. A Postcondition may use the latest successful Observation, or a named evidence map such as `evidence={"applied": (applied_result, "mas.upn.qos-delta-applied"), "parsed": (parsed_result, "mas.ssm.n1-modify-parsed")}`. For an evidence map, Runtime resolves each exact CallResult from the current Run and asks Host to verify the requested guarantee; the Check receives the corresponding output values by keyword. Missing, stale, foreign or unverified facts yield `UNKNOWN` before Check evaluation. A successful Observation still advances the observation epoch and invalidates earlier goal passes. A later Operation also invalidates earlier goal passes; a final evidence-map Postcondition can re-establish the declared goal checks against verified outputs from earlier calls in the same Run. A raised Check exception is recorded as `UNKNOWN` (`CHECK_EXCEPTION`); a non-`Verdict` return is an invalid Check result (`INVALID_CHECK_RESULT`), not `UNKNOWN`.

Nodes may use only the stages they need. To return `SUCCEEDED`, every declared `goal_check` must have a current `PASS` from the latest goal-verification phase, and no later Operation or successful Observation may occur before termination. An Operation or successful Observation invalidates earlier goal passes. A Procedure may re-evaluate goals after the final Operation using either the latest Observation or named, Host-verified call evidence from the same Run. `ctx.succeed()` and Procedure termination both enforce this gate. A blocked, failed or uncertain required stage precludes success. Operation success, `COMMITTED` or a Node return value alone cannot satisfy the gate.

The Procedure can return `ctx.fail(reason: str)` for known failure, `ctx.unknown(reason: str)` for unresolved facts or effects, or `ctx.stop()` to propagate the recorded blocking stage result. All return `ExecutionOutcome`. Default terminal mappings are `DENIED → SAFE_STOPPED`, known call / Check `FAIL → FAILED`, and Check `UNKNOWN` / uncertain mutation `OUTCOME_UNKNOWN → UNRESOLVED`. A source Node may override a call result with `failure_routes` or a Check result with `on_fail` / `on_unknown`; every override must remain non-success and is recorded as the Node's terminal RunStatus. These routes never rewrite the underlying `MutationRecord`: an `OUTCOME_UNKNOWN` mutation remains unknown, cannot satisfy a Goal, and is not safe to retry. In particular, a source route of `OUTCOME_UNKNOWN → SAFE_STOPPED` means only that the Procedure stops with that declared terminal status; it does not prove that the external effect was absent or resolved. Host reconciliation and the original Receipt remain authoritative. Invalid bindings, invalid route declarations, missing or malformed Mutation/Receipt proofs, invalid Host statuses and invalid Host dispatch accounting cannot be softened by a Skill route. To return `SUCCEEDED`, every declared `goal_check` must have a current `PASS` from the latest goal-verification phase, with no later Operation or successful Observation. An incomplete goal yields `INCOMPLETE_GOAL_CHECKS`; a previously passing goal invalidated by a later stage yields `STALE_GOAL_CHECK`. Calling `ctx.stop()` without a recorded blocker is an invalid termination.

## 5. Outcome, Evidence, Receipt, Reconcile and action budget

### 5.1 Action budget

The Host supplies a positive per-Invocation action budget. The Skill may declare an optional positive `limits.maxActions`, represented by `SkillContract.max_actions`. Runtime applies the effective ceiling `min(host_budget, skill_max_actions)` (or the Host budget when the Skill has no ceiling) and passes that effective value to HostPort. Before dispatching another Skill action, Runtime refuses with `ACTION_BUDGET_EXCEEDED` when its Skill-originated action count has reached the ceiling.

Each actually dispatched Skill Operation or Observation consumes one action. A Host result explicitly marked `dispatched=False` means that no requested external action was dispatched (for example, a pre-dispatch refusal or dedupe resolution), so Runtime refunds the provisional Skill-action count; an omitted/unknown dispatch flag is counted conservatively. Any Host-owned Reconcile READ used to reach that result still consumes the same effective budget and is counted in the Host's authoritative ledger rather than Runtime's `RunResult.actions_used`. The Host must reserve/check that shared budget before every Owner or Provider dispatch, including internal Reconcile.

For the pinned MAS source, Create retains `maxActions=32` for 13 Owner occurrences and Modify retains `maxActions=16` for 2 Owner occurrences. These are Skill ceilings, not claims that the Host's wider budget is 32 or 16.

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

## 6. Protocol and integration boundaries

| Concern | Boundary | Responsibility |
|---|---|---|
| HTTP/2 | Transport | Protocol connection/stream transport |
| 3GPP SBI | SBI Provider | Maps SBI/OpenAPI operations to Capability calls over a Transport |
| OpenAPI source | Schema Catalog / Provider input | Preserve source documents and their references; do not embed the whole catalog in Runtime |
| NAS | Codec Provider | Encode/decode NAS and expose a codec-specific result contract |
| NGAP | Codec Provider | Encode/decode NGAP and expose a codec-specific result contract |
| Inbound AMF Handler | Ingress Plugin | Receives the AMF-specific request and creates a Host Invocation |

Additional rules:

- Runtime core does not implement HTTP/2, SBI, NAS, or NGAP protocol stacks.
- SBI Provider may use an HTTP/2 Transport. An HTTP timeout after a Mutation request was sent is not proof that the Mutation failed.
- NAS/NGAP are not represented as OpenAPI. Codec Providers expose decode-result contracts with protocol/release identity and diagnostic information.
- A Codec is not invoked during Skill selection. The Resolver must not depend on decoding that can only happen after a Skill is selected.
- The AMF-specific `ca-ngc-plugin` ingress route remains a plugin responsibility; it is not a generic HTTP server embedded in Runtime.

## 7. CLI target

~~~bash
ca dispatch ./skills --input request.json [--retry-of-receipt <receipt-ref>]
ca run ./skills/file-transfer --input request.json [--retry-of-receipt <receipt-ref>]
~~~

Both commands take a JSON object with `type` and optional `input` (see Section 2.1). `dispatch` validates the request, evaluates each candidate Skill's `when.py`, and requires exactly one match. `run` explicitly selects a Skill directory, skips Resolver matching and does not require or load `when.py`; it still requires `SKILL.md`/Skill ID validation, Host request validation, Contract binding and authorization. The optional `--retry-of-receipt` flag supplies Host Invocation metadata and is never added to the Skill request body. These commands describe target interfaces.

Both commands write exactly one UTF-8 JSON object to stdout; human-readable logs, if any, go to stderr. The result has this shape:

~~~json
{
  "runId": "run-001",
  "skillId": "file-transfer",
  "verdicts": [
    {"stage": "PRECONDITION", "nodeId": {"skillId": "file-transfer", "procedure": "scripts.procedure.transfer", "node": "scripts.procedure.prepare"}, "check": "scripts.procedure.transfer_ready", "verdict": "PASS", "observationEpoch": null, "diagnosticCode": null},
    {"stage": "POSTCONDITION", "nodeId": {"skillId": "file-transfer", "procedure": "scripts.procedure.transfer", "node": "scripts.procedure.prepare"}, "check": "scripts.procedure.transfer_prepared", "verdict": "PASS", "observationEpoch": 1, "diagnosticCode": null}
  ],
  "outcome": {
    "status": "SUCCEEDED",
    "reason": null,
    "mutations": [{"commitState": "COMMITTED", "receiptRef": "receipt-001"}]
  },
  "evidenceRefs": ["evidence-001"],
  "receiptRefs": ["receipt-001"],
  "error": null
}
~~~

`runId` is null until a Run starts. `skillId` is the `SKILL.md` frontmatter `name` of the uniquely selected or explicitly targeted Skill when known, otherwise null. `verdicts` is an execution-ordered array; each item contains `stage` (`PRECONDITION` or `POSTCONDITION`), `nodeId` as `{skillId, procedure, node}` (the Skill ID plus the Procedure and Node Python qualified names), fully qualified `check`, `verdict` (`PASS`, `FAIL`, `UNKNOWN`, or null when no valid Verdict was produced), `observationEpoch` (integer for a Postcondition, otherwise null), and `diagnosticCode` (or null). `outcome` is null before a Run starts; otherwise it contains the Run `status`, optional stable `reason` code, and `mutations` array of `{commitState, receiptRef}`. `evidenceRefs` and `receiptRefs` are arrays of reference strings. `error` is null or `{code, message}`; it is populated for pre-run errors and for terminal Runtime diagnostics.

A pre-run error has `runId: null`, `outcome: null`, empty `verdicts`/reference arrays, and a non-null `error`; `skillId` is populated only if a unique/explicit target is already known. For example, a `ca dispatch` with no matching Skill returns:

~~~json
{
  "runId": null,
  "skillId": null,
  "verdicts": [],
  "outcome": null,
  "evidenceRefs": [],
  "receiptRefs": [],
  "error": {"code": "NO_SKILL_MATCHED", "message": "No Skill matched the validated request"}
}
~~~

Pre-run codes are `INVALID_REQUEST`, `NO_SKILL_MATCHED`, `AMBIGUOUS_SKILL_MATCH`, `SELECTION_ERROR`, `BINDING_ERROR`, and `RETRY_NOT_ELIGIBLE` (exit 2). In-Run diagnostics map as follows: `INVALID_CHECK_CALLABLE`, `INVALID_CHECK_RESULT`, `STALE_GOAL_CHECK`, `DUPLICATE_MUTATION`, `RETRY_REQUIRED`, `RETRY_TARGET_MISMATCH`, and `AUTHORIZATION_DENIED` produce `FAILED` or `SAFE_STOPPED` (exit 1); `CHECK_EXCEPTION`, `MUTATION_PENDING`, and `MUTATION_OUTCOME_UNKNOWN` produce `UNRESOLVED` (exit 3). Exit codes are 0 for `SUCCEEDED`, 1 for `FAILED` or `SAFE_STOPPED`, 2 for a pre-run request/selection/binding/retry error, and 3 for `UNRESOLVED`.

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
- a custom Compiler, AST frontend, or static Graph IR;
- a LangGraph dependency;
- YAML Procedure support or CA-SL YAML migration/compatibility.

These non-goals do not relax the semantic requirements in Sections 4 and 5.

## 9. Trust model

Trusted Skill entry modules and their imports must be side-effect-free at load time. At execution, Skill code and local helpers may use only pure computation on explicit inputs and the documented Runtime API. Direct filesystem reads or writes, network, subprocesses, ambient clock and randomness, and mutable global state are outside the authoring contract. Route required external facts and effects through an authorized Host Capability. Review and focused tests check this convention. Python code runs with process privileges, without a sandbox or a static proof of conformance, determinism, or path coverage.

## 10. Relationship to CA-SL 1.6.0 and ca-agent-next

- Existing CA-SL 1.6.0 YAML semantics are unchanged.
- The Python prototype uses dynamic, observed control flow. It is not equivalent to the CA-SL 1.6.0 static DAG, its explicit routes or its static validation guarantees. Selection also differs in Host schema registration and the handling of zero or multiple matches.
- No YAML compatibility layer is in scope.
- `ca-runtime-next` is an independent prototype repository for now.
- After the design and a runnable vertical slice are validated, its stable decisions can be incorporated into `ca-agent-next`, the central CA design/governance/integration repository. This future integration is not part of the current prototype baseline.
