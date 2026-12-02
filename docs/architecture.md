# CA Runtime Next — Architecture Baseline

**Status:** prototype design baseline  
**Scope:** Python-native Skill selection and deterministic execution  
**Non-goal:** production-grade Runtime platform

This document records the intended first prototype architecture. It is not evidence that the described APIs or adapters are already implemented.

## 1. Design goals

- Use ordinary Python for Skill selection and Procedure authoring.
- Keep the authoring surface small: `when()`, a declarative Skill contract, `@procedure`, and `@node`.
- Use Python function calls and normal control flow as the executed path; do not require authors to maintain a separate graph description.
- Keep Runtime core small and local-first.
- Preserve CA execution semantics and explicit uncertainty.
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
│   ├── checks.py       # optional
│   ├── tools/          # optional Skill-local tools
│   └── lib/            # optional helpers
├── references/         # optional
└── assets/             # optional
~~~

Do not add another mandatory CA-specific directory layer below `scripts/`. Keep the standard Skill surface recognizable. `tools/`, `lib/`, `references/`, and `assets/` are optional and should exist only when needed.

### 2.1 `scripts/when.py` — selection

Expose a plain function:

~~~python
def when(event) -> bool:
    return (
        event.intent == "file_transfer"
        and event.operation == "start"
    )
~~~

Rules:

- The Resolver calls `when(event)` using a Host-validated event projection.
- Return a real Boolean. Do not use an implicit priority or "first match wins" rule to hide ambiguous selection.
- Zero matches produces `NO_SKILL_MATCHED`; multiple matches produces `AMBIGUOUS_SKILL_MATCH`.
- Exceptions are Selection Errors, not silent `False` results.
- The function must be deterministic and side-effect-free: no current-time/random inputs, file/network writes, Tool calls, Capability calls, Provider calls, or Codec calls.
- This is a trusted-code convention enforced by review/tests, not a Python sandbox. Importing the module can execute top-level code, so imports must also be side-effect-free.

Separating `when.py` allows the Resolver to load selection logic without importing the Procedure module or initializing execution Providers.

### 2.2 `scripts/contract.py` — Skill contract

Expose a declarative Python contract object. Its initial responsibilities are:

- Skill input and output types/schema;
- required Capability references;
- only those Skill-level constraints that are necessary for the Demo.

A Skill references canonical Capability objects exported by a Provider SDK or Capability Catalog. It must not redefine the Capability identity or duplicate its behavior contract. The Provider/Owner remains responsible for the Capability's arguments, result schema, Outcome semantics, mutation behavior, Evidence requirements, and Receipt guarantees.

The contract does not list internal Nodes. Nodes are Procedure implementation details, not Skill-level public dependencies.

The contract is not the existing CA-SL 1.6.0 YAML contract. This Python object is a separate prototype convention. Existing CA-SL 1.6.0 YAML semantics remain unchanged.

### 2.3 `scripts/procedure.py` — execution

Use ordinary Python functions and control flow, with two decorators:

~~~python
from ca_runtime import node, procedure

@node
def parse_n1(ctx):
    return ctx.operation(
        N1_MODIFY_PARSE,
        supi=ctx.input.supi,
        pdu_session_id=ctx.input.pdu_session_id,
    )

@node
def apply_qos_delta(ctx, parsed):
    return ctx.operation(
        QOS_DELTA,
        qfi=parsed.qfi,
        five_qi=parsed.five_qi,
    )

@procedure
def main(ctx):
    parsed = parse_n1(ctx)
    if not parsed.succeeded:
        return ctx.resolve(parsed)

    applied = apply_qos_delta(ctx, parsed.output)
    return ctx.resolve(applied)
~~~

The example shows the intended style only; the package is not yet implemented.

- `@procedure` identifies the Skill execution entry point.
- `@node` identifies a separately recorded execution boundary.
- The default Node identity is derived from the Skill identity, Procedure identity, and Python function qualified name. Authors do not need to repeat string Node IDs.
- Renaming a function changes its derived Node identity. Persisted execution records must be bound to the code/Skill version; cross-version resume must not assume a renamed Node is the same operation.
- An explicit Node identity override may be considered only for a demonstrated need for identity stability across refactors; it is not required in the initial authoring model.
- Python function calls, `if`, and `match` determine the actual execution path. The Runtime records the path actually taken; it does not build a static graph or guarantee whole-program static analysis.
- A Node need not contain every stage. Stages are explicit when present and must not be fabricated merely to fill a template.

### 2.4 `checks.py`, `tools/`, and `lib/`

- `checks.py` contains optional reusable, preferably pure check functions.
- `tools/` contains Skill-local utilities. Ordinary local computation or local file processing may live here.
- `lib/` contains reusable helpers and data models that are not tools.
- Local Tools are not shared Capabilities and do not acquire Capability identity merely because they are Python functions.
- A Tool that performs a governed external side effect, requires authorization, has an Owner, or needs Evidence/Receipt handling must use the Host/Capability boundary rather than bypassing it.

## 3. Runtime components

### Resolver

- Discovers the installed/available Skill candidates for the current Host context.
- Loads and evaluates each candidate's `when()`.
- Operates only on the validated event projection.
- Requires an unambiguous selection.
- Does not load or execute the selected Procedure until selection succeeds.

### Execution Runtime

- Loads the selected Skill's Procedure.
- Invokes the `@procedure` entry point.
- Wraps `@node` calls with Node lifecycle recording.
- Exposes Precondition, Operation, Observation, and Postcondition APIs through the Execution Context.
- Records basic structured execution events and the actual Python call path.
- Does not require a custom Compiler, Python AST frontend, Graph IR, or LangGraph.

### Host

- Creates and validates Invocation context.
- Supplies the validated event/input projection.
- Enforces authorization for governed Capability calls.
- Mediates Evidence and Receipt provenance/verification boundaries.
- Coordinates reconciliation for uncertain Mutation outcomes.
- Owns the external response/delivery obligation.

### Capability and Provider layer

- Capability identity is stable and Provider/Catalog-owned.
- The current CA model's Capability-to-Callable one-to-one relationship remains the identity rule.
- A Skill's `contract.py` declares references to required Capability objects; the Procedure uses those same objects.
- Provider implements the Callable and reports the declared result/Outcome contract.
- Runtime checks that Procedure usage is within the Skill's declared requirements and that Provider contracts are available.

## 4. Four execution stages

| Stage | Responsibility | Important distinction |
|---|---|---|
| Precondition | Determine whether the operation is allowed/ready to start | A failed or unknown precondition must not silently proceed |
| Operation | Invoke the declared action/Capability | Governed external side effects pass through Host authorization |
| Observation | Obtain actual state or execution facts | Observation is an action/read, not merely a Boolean predicate |
| Postcondition | Evaluate whether the required result was achieved | A successful call does not by itself prove the business goal |

The four stages are semantic roles, not a requirement that every Node mechanically executes four functions. A real flow may omit an unnecessary Observation or may have an Observation-focused Node.

### Check verdicts and execution Outcomes

Keep check verdicts separate from execution Outcomes:

- Check verdict: `PASS`, `FAIL`, `UNKNOWN`.
- Execution Outcomes include success, failure, denial, not committed, and outcome unknown as appropriate to the operation contract.

Do not collapse these into a single Boolean. An exception, missing observation, or unavailable Evidence must not be guessed into success or failure.

## 5. Evidence, Mutation Receipt, and Reconcile

- Evidence carries provenance and source/Owner identity.
- Procedure code may request or consume Evidence, but cannot self-assert that its own Evidence is independently verified.
- Host/Owner boundaries are responsible for the relevant verification guarantees.
- A mutating Capability produces or references a Receipt with a stable operation identity and enough information to determine what happened.
- If a Mutation returns `OUTCOME_UNKNOWN`, the Runtime must reconcile using the Receipt/Owner before any retry.
- Reconciliation may establish committed, not committed, or still unknown. The Runtime must preserve uncertainty if it cannot be resolved.
- Do not add a generalized retry/compensation framework to the Demo.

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

The desired local developer interface is:

~~~bash
ca dispatch ./skills --input request.json
ca run ./skills/example/scripts/procedure.py --input request.json
~~~

- `ca dispatch`: evaluate candidate `when()` functions, require one match, then execute.
- `ca run`: run a specifically selected Procedure directly.
- Both commands should emit a final Outcome and basic structured execution records.

These are target commands only; do not document them as available until implemented and tested.

## 8. Demo scope and explicit non-goals

The first prototype should demonstrate a real local execution path with a small CLI, basic structured records, focused tests, and one vertical example.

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

The initial Runtime executes trusted Python code. Importing `when.py`, `contract.py`, or `procedure.py` can execute top-level Python statements. Decorators do not provide a sandbox.

The prototype does not support untrusted third-party Skill execution and must not claim sandboxing, isolation, or safe execution of hostile code. Keep imports and selection code side-effect-free by convention and tests.

## 10. Relationship to CA-SL 1.6.0 and ca-agent-next

- Existing CA-SL 1.6.0 YAML semantics are unchanged.
- This repository explores a separate Python-native prototype convention; it is not an implicit format migration.
- No YAML compatibility layer is in scope.
- `ca-runtime-next` is an independent prototype repository for now.
- After the design and a runnable vertical slice are validated, its stable decisions can be incorporated into `ca-agent-next`, the central CA design/governance/integration repository. This future integration is not part of the current prototype baseline.
