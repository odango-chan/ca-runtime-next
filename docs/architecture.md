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
└── scripts/
    ├── when.py
    ├── contract.py
    └── procedure.py
~~~

`SKILL.md` and explicitly referenced resources are the general Agent entry points. The three Python entry modules are consumed by CA tooling. `@check` is a core authoring decorator, not a separate Runtime entry point; check functions are not a separate entry module: define them in `procedure.py` or import them from an optional helper module. Optional `tools/` and `lib/` hold Skill-local helpers under the same purity rules as Procedure. `checks.py` is optional and has no special loader convention.

### 2.1 Selection and input validation

The Host maps an authenticated ingress Invocation to a read-only `SelectionEvent(type: str, input: TypedRequest | None)`. The Host maps the ingress route to a registered, nonempty event type and validates the request against that type's shared request schema before calling the Resolver. The Demo declares one schema per event type in Host configuration so selection can use typed input without loading a Skill's Contract or Provider. For `file_transfer.start`, input requires a nonempty string `file_id`. The form with no input is allowed only for an event type configured without a request schema. Reject unregistered types, unexpected fields, missing or null required input, and invalid field values as `INVALID_REQUEST`. For an input-free type, missing and null input both project to `None`. Identity, credentials, raw headers and internal Invocation state stay with the Host.

~~~python
def when(event) -> bool:
    return event.type == "file_transfer.start" and event.input is not None
~~~

The Resolver evaluates only the installed candidates' independent `when.py` modules. Each must export a callable named `when` and return an actual `bool`. A missing entry, import error, exception or other return type aborts selection as `SELECTION_ERROR`, even if another candidate matched. After all candidates were evaluated successfully, zero matches returns `NO_SKILL_MATCHED`, two or more returns `AMBIGUOUS_SKILL_MATCH`, and one proceeds to binding. Selection errors create no Run. Selection imports must not reach the Contract, Procedure, Provider, Codec or Tool modules, and `when()` may use only its event and pure helpers. The prototype uses no priority, semantic fallback or LLM disambiguation. This is a Python prototype selection protocol, including its Host-level schema and match policies.

### 2.2 Thin Skill contract

The selected Skill exports one `SkillContract(event_type: str, request_schema: type | None, capabilities: tuple[Capability, ...])` as `CONTRACT`. The request schema is the shared request type registered for the event type. The Host checks that the bound contract agrees with the validated event type and schema before starting a Run. A mismatch, unavailable binding or noncanonical reference is `BINDING_ERROR`. Skill context for this Demo is the typed input and Runtime-managed Invocation. No separate context schema is needed.

~~~python
# scripts/contract.py
from ca_runtime import SkillContract
from demo_owner.capabilities import PREPARE_TRANSFER, READ_TRANSFER
from demo_requests import StartTransferRequest

CONTRACT = SkillContract(
    event_type="file_transfer.start",
    request_schema=StartTransferRequest,
    capabilities=(PREPARE_TRANSFER, READ_TRANSFER),
)
~~~

The example package names illustrate intended imports. A canonical Capability is an immutable reference exported by its installed Owner/Provider package. The Host binds each trusted export to exactly one Callable and rejects a second Capability for that same Callable. It checks object identity against that export, including when a Procedure uses the reference. Identity, Callable ID, argument/result schemas, mutation classification, Outcome, Evidence and Receipt contracts belong to the Owner/Provider. A Skill cannot declare substitute objects, string IDs, duplicate Capability contracts or internal Nodes as dependencies. There is no separate Capability Catalog.

### 2.3 Procedure, Nodes and exceptions

The Procedure module must register exactly one module-level `@procedure` entry `(ctx: ExecutionContext) -> ExecutionOutcome`. Missing or multiple entries and duplicate Node registrations fail binding. Only module-level functions in the Procedure module may register as `@node`. A function decorated with `@check` is a Check callable, not a Node or Procedure entry; it accepts explicit facts and returns a `Verdict`. Check functions may be defined in `procedure.py` or imported from an optional helper module. Ordinary helper functions remain available for pure computation. Node calls can repeat in bounded loops or call another registered Node. Recursive activation of a Node already on the call stack is rejected.

A `nodeId` is the tuple of Skill ID, Procedure qualified name and Node qualified name. At Node entry the Runtime allocates a strictly increasing, Invocation-wide index starting at 1. The record key is `(invocationId, nodeId, index)`; each record includes the parent index (if any), entry and exit status, and Skill/code version. Separate runs have separate Invocation IDs. Renaming changes the logical identity.

A Node returns ordinary data to its caller, including a context-minted Outcome if the caller will propagate it. Only the Procedure returns a terminal Outcome minted by its current context. An invalid Procedure return or uncaught exception terminates the Run and closes active Node records. Use `FAILED` for a known local error when no uncertain effect or required unknown check exists. Preserve `UNRESOLVED` for an unknown required check or Mutation, including a lost response after possible submission. A known committed Mutation retains its commit state and Receipt even if later Python code fails. Host dispatch errors must be classified by the Host as definitely unsent or potentially submitted. Catching a Python exception does not clear a Runtime-recorded blocking result.

`@check` is a lightweight marker on a callable; it does not execute the function or create a registration file. `ctx.precondition()` and `ctx.postcondition()` accept only callables marked with `@check`. Passing an unmarked callable, or one marked with `@node` or `@procedure`, is invalid Check use: the stage API records `INVALID_CHECK_CALLABLE`, terminates the Run as `FAILED`, and emits a diagnostic (exit 1). The three core decorators are mutually exclusive; a callable carrying more than one decorator marker fails binding with `BINDING_ERROR` before a Run starts. Calling a `@check` function directly is ordinary Python evaluation and does not record a Runtime Check Verdict. There is no registry or `checks.py` directory scan. The marker does not prove purity or sandbox Python; purity remains an authoring constraint on trusted code, checked by review and focused tests. When evaluated through either stage API, a Check that raises is recorded as `Verdict.UNKNOWN` with `CHECK_EXCEPTION` and makes the Run `UNRESOLVED` (exit 3). A Check that returns `bool`, `None`, or any other non-`Verdict` value is an invalid result (`INVALID_CHECK_RESULT`) and makes the Run `FAILED` with a diagnostic (exit 1). An explicit `Verdict.FAIL` makes the Run `FAILED` (exit 1); `Verdict.UNKNOWN` makes it `UNRESOLVED` (exit 3); only `Verdict.PASS` continues.

The [README example](../README.md#procedure-example) illustrates these target interfaces.

## 3. Runtime components and Host port

The call chain is `Procedure → ExecutionContext → HostPort → Provider/Owner`. Runtime loads the bound Procedure, checks Capability membership, orchestrates stages, validates `@check` results, and records the actual path. Host validates Invocation and bindings, owns authorization, Evidence and Receipt verification, coordinates reconciliation, and owns the external response or delivery. Provider implements the Callable. Owner attests facts and resolves Mutation status. Transport, SBI, Codec and Ingress remain separate adapters.

~~~python
class HostPort(Protocol):
    def authorize(self, invocation: Invocation, capability: Capability,
                  args: Mapping) -> Authorization | None: ...
    def invoke(self, authorization: Authorization) -> CallResult: ...
    def verify_evidence(self, invocation: Invocation, evidence: Evidence,
                        expected: EvidenceScope) -> bool: ...
    def reconcile(self, invocation: Invocation, receipt: Receipt) -> CommitState: ...
~~~

`Authorization` is an opaque Host-issued grant bound to the Invocation, Capability and validated arguments for one call. A denied request yields `None`, which the context records as `DENIED` without dispatch. Host consumes the grant, enforces the Mutation guard, validates Provider results and checks the Receipt binding before exposing a result. The authoring API does not expose HostPort to Skill code. All governed reads and mutations use this route. `CallResult` contains `outcome: ExecutionOutcome`, `output: object | None`, and zero or more Host-verified Evidence records. The Runtime records results, but does not itself attest facts or decide authorization.

## 4. Four execution stages

| Context method | Return | Runtime behavior |
|---|---|---|
| `precondition(check: Check, **facts)` | `Verdict` | Evaluate a pure `@check` readiness function. A required `FAIL` or `UNKNOWN` blocks Operation. |
| `operation(capability, **args)` | `CallResult` | Invoke a declared Capability through HostPort, and record the call outcome and any Receipt. |
| `observe(capability, **args)` | `CallResult` | Invoke a declared read-only Capability through HostPort. Obtain facts and verified Evidence for checks. |
| `postcondition(check: Check, *, observation)` | `Verdict` | Evaluate a pure `@check` goal function against the latest successful Host-verified Observation from this context. |

A Check is a callable marked with `@check`; it returns `Verdict.PASS`, `Verdict.FAIL` or `Verdict.UNKNOWN` (not `bool`). Host validates any Evidence required by the Owner's fact contract for source, scope and freshness. Runtime accepts only the latest OK Observation result issued by the current context after the last Operation (or in the current read-only flow), and supplies its verified output as the Postcondition callable's sole argument. Each successful Host-verified Observation advances a monotonically increasing observation epoch and invalidates every earlier goal Postcondition result. Each goal Check result is recorded against the epoch of the Observation it evaluated. Missing, stale or unverified required facts yield `UNKNOWN` before Check evaluation. A raised Check exception is recorded as `UNKNOWN` (`CHECK_EXCEPTION`); a non-`Verdict` return is an invalid Check result (`INVALID_CHECK_RESULT`), not `UNKNOWN`.

Nodes may use only the stages they need. To return `SUCCEEDED`, the Procedure must evaluate at least one goal Postcondition against the latest successful Observation epoch after its last Operation (or after obtaining the goal facts in a read-only flow). All goal Checks recorded for that latest epoch must be `PASS`, and no later Operation or successful Observation may occur before termination. Each Operation invalidates earlier goal evidence and requires a new successful Observation; each later successful Observation advances the epoch and invalidates all goal PASS results from earlier epochs. Thus, after a Postcondition passes, another successful Observation makes that PASS stale: `ctx.succeed()` without re-evaluating the goal checks against the new latest Observation terminates as `FAILED` with `STALE_GOAL_CHECK` (exit 1). Re-evaluation against the latest Observation may establish a new current-epoch PASS. `ctx.succeed()` and Procedure termination both enforce this gate. A blocked, failed or uncertain required stage precludes success. Operation success, `COMMITTED` or a Node return value alone cannot satisfy the gate.

The Procedure can return `ctx.fail(reason: str)` for known failure, `ctx.unknown(reason: str)` for unresolved facts or effects, or `ctx.stop()` to propagate the recorded blocking stage result. All return `ExecutionOutcome`. For a known denial, the terminal status is `SAFE_STOPPED`; for a known call or Check failure (including an invalid Check callable or non-`Verdict` return) it is `FAILED`. A Check exception or explicit `Verdict.UNKNOWN`, and any outstanding uncertain effect, yields `UNRESOLVED`, even if Procedure code requests a different terminal status. A success request without a goal Check for the latest successful Observation epoch yields `FAILED` unless outstanding uncertainty or denial determines the terminal result. Calling `ctx.stop()` without a recorded blocker is an invalid termination and follows the same rule.

## 5. Outcome, Evidence, Receipt and Reconcile

| Type | Minimal fields and meaning |
|---|---|
| `Verdict` | Enum `PASS / FAIL / UNKNOWN`. The result of evaluating a check. |
| `ExecutionOutcome` | `status`, optional `reason`, and `mutations: tuple[MutationRecord, ...]`, empty when no effect was submitted. Call statuses are `OK / FAILED / DENIED / OUTCOME_UNKNOWN`. A dispatched Mutation can report `OK` only with verified `COMMITTED`. Run statuses are `SUCCEEDED / FAILED / SAFE_STOPPED / UNRESOLVED`. |
| `MutationRecord` | `commit_state: CommitState` and `receipt: Receipt`. Each Mutation call records its own entry and the Run retains all entries. |
| `CommitState` | `COMMITTED / NOT_COMMITTED / OUTCOME_UNKNOWN`. Independent of the business verdict. Every dispatched Mutation records a state and Receipt. |
| `Evidence` | `ref`, `source`, `owner_id`, `scope` (Invocation, Capability and subject), and `observed_at` with a Host-checked freshness bound. Host or Owner produces or validates the record. |
| `Receipt` | `ref`, `original_invocation_id`, `owner_id`, `capability_id` and `mutation_key`. The key identifies the logical effect across retries, covering the target and intended change. |

Host allocates a correlation Receipt before dispatch and binds it to the Owner's result or reconciliation handle when available. A missing response or invalid Receipt after possible submission records `OUTCOME_UNKNOWN` against that original correlation Receipt. A definitely unsent dispatch failure records `FAILED` and releases the reservation. A known pre-dispatch denial has no dispatched Mutation. Neither a transport error nor a malformed response proves `NOT_COMMITTED`.

Host derives the stable mutation key from the Owner's operation contract and validated arguments. Before submission, Host reserves the key and rejects duplicate dispatch for a pending, committed or unknown effect in its tracked scope, including a later Invocation with the same key. Runtime blocks further Procedure stages while an effect is unresolved. On an uncertain call, Host may first reconcile using the original Receipt under the appropriate authorization. If Host cannot resolve it before emitting the call result, the Run terminates as `UNRESOLVED` and later reconciliation updates the Host record without rewriting the completed Run. Reconcile has three results:

- `COMMITTED` records the existing effect and keeps duplicate submission blocked. If resolved before the call result, the Host may report `OK` with that verified state and the current Run proceeds via Observation/Postcondition.
- `NOT_COMMITTED` removes the ambiguity. A fresh, explicitly requested and authorized attempt may proceed.
- `OUTCOME_UNKNOWN`, an unavailable Owner or an unverifiable reply leaves the key blocked and the Run `UNRESOLVED`.

No automatic retry is implied. A new Invocation does not clear an unresolved key. The Demo must exercise the guard across Invocations within a single Host session. The guard is scoped to one Host session. Cross-process retry and crash recovery are outside the Demo; acceptance of retries must be tested against the original live Host session and Receipt.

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
ca dispatch ./skills --input request.json
ca run ./skills/file-transfer --input request.json
~~~

Both commands take a JSON object with `type` and optional `input` (see Section 2.1). `dispatch` selects from a directory of installed Skills. `run` explicitly selects a Skill directory, skips Resolver matching, and still requires Host validation, Contract binding and authorization. These commands describe target interfaces.

Both emit a JSON result with a nullable `runId`, nullable `skillId`, `verdicts`, nullable `outcome`, `evidenceRefs`, `receiptRefs` and an `error` code for pre-run errors. Exit codes are 0 for `SUCCEEDED`, 1 for `FAILED` or `SAFE_STOPPED`, 2 for a pre-run request/selection/binding error and 3 for `UNRESOLVED`.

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
