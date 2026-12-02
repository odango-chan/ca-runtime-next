# ADR 0001: Python-native Skill selection and execution

- **Status:** Proposed (pending PR #2 acceptance)
- **Date:** 2026-12-02
- **Scope:** ca-runtime-next 0.x prototype only

## Context

The existing CA work has deterministic execution semantics expressed through a structured contract/procedure model. For an independently openable prototype, the authoring experience should be easier to read and execute without first building a new language toolchain.

The prototype is also intended to be understandable to the broader Agent Skill ecosystem. A top-level `SKILL.md` and familiar `scripts/` directory should remain usable outside CA; CA-specific entry points should be optional conventions rather than a replacement Skill format.

The first release is a Demo, not a production platform. It should validate the CA semantics with minimal implementation and avoid unnecessary production DFX.

## Decision

Adopt a Python-native authoring convention:

- General Agents read `SKILL.md` and explicit resources. The following three Python modules are CA entry points.
- `scripts/when.py` exports a plain `when(event: SelectionEvent) -> bool` function over a Host-validated type and typed input. The Skill ID is the `name` field in `SKILL.md` frontmatter and is unique among installed Skills.
- `scripts/contract.py` declares the event type, shared request schema and canonical Owner/Provider Capability object references.
- `scripts/procedure.py` defines the executable Procedure with `@procedure`, independently recorded Nodes with `@node`, and deterministic check functions with the core `@check` decorator.
- Add `scripts/tools/` and `scripts/lib/` only as needed. Check functions may be colocated in `procedure.py` or imported from optional helpers; `checks.py` is not mandatory and has no special loader role.
- An executable Skill should keep deterministic pytest tests in its own optional `tests/` directory, using ordinary test functions, fixtures and parametrization. An optional `case_id` marker preserves Case identity without introducing a Case DSL. Optional `evals/` is reserved for LLM/behavioral evaluations, not deterministic Runtime tests.
- Skill-local `tests/` and `evals/` are development assets, not Runtime entry points; Runtime never loads or scans them. Pytest is a development/test dependency, never a Runtime dependency. Runtime's own unit/integration tests remain in the Runtime repository's top-level `tests/`.
- Keep tests/evals in Skill source packages for reproducibility; a production Runtime bundle may omit them as development-only assets.
- Node identity defaults to the Skill/Procedure/function qualified name; an Invocation-wide index distinguishes repeat and nested calls.
- Normal Python calls and control flow define the executed path. The Runtime records the path actually taken.

The Runtime is a small set of cooperating responsibilities:

- Resolver evaluates `when()` independently and requires exactly one match. Invalid requests, evaluation errors and ambiguous selection are explicit failures before a Run.
- Execution Runtime runs the Procedure and Node lifecycle.
- Host owns Invocation, authorization, Evidence/Receipt boundaries, reconciliation coordination, and response obligations.
- Procedure uses ExecutionContext, which calls HostPort before any Provider/Owner operation.
- Transport, SBI, Codec, and Ingress implementations remain separate extension boundaries.

Enforce the [stage and Outcome rules](../architecture.md#4-four-execution-stages) on the executed path. `@check` is a core decorator for pure functions returning the explicit `Verdict` enum; it is not a Boolean predicate shortcut. Business success requires a goal Postcondition aggregate of PASS against the latest successful Observation epoch. Host verifies Evidence and Receipt binding, reconciles uncertain effects, and permits a retry only through a new, explicitly requested and re-authorized Invocation referencing a reconciled `NOT_COMMITTED` Receipt; the retry creates a new linked Receipt. Mutation-key projection and CLI result/exit semantics are specified in the [Runtime architecture](../architecture.md#5-outcome-evidence-receipt-and-reconcile) and [CLI contract](../architecture.md#7-cli-target).

## Consequences

### Positive

- Skill authors use familiar Python syntax and can run a Procedure directly through a small CLI once implemented.
- Selection and execution are separate files and lifecycle phases.
- No custom Compiler, Python AST frontend, Graph IR, or mandatory LangGraph dependency is needed for the first Demo.
- Protocol-specific dependencies do not inflate the Runtime core.
- The same Skill can retain a general `SKILL.md` for non-CA LLMs.

### Trade-offs and constraints

- Import and execution follow the [trusted-code constraints](../architecture.md#9-trust-model), including pure computation and Runtime APIs only. These constraints rely on review and tests. Python execution is not sandboxed.
- Actual runtime records do not provide static proof of determinism or CA-SL 1.6.0 DAG and route conformance. Selection uses the prototype's explicit no-match and ambiguity rules.
- Renaming a Node function changes its default Node identity; persisted records must be associated with a Skill/code version.
- The Python convention is not a silent replacement for CA-SL 1.6.0 YAML. Existing semantics remain unchanged until a separate migration decision is made.

## Alternatives considered

### Keep YAML as the only authoring interface

Rejected for this prototype because it retains a second authoring language and the verbosity that motivated the experiment. Existing CA-SL 1.6.0 YAML remains unchanged as an existing specification; this ADR does not migrate it.

### Build a custom Python Compiler / AST frontend

Deferred. It would add a compiler surface before the Demo has proven that static graph extraction is necessary. The first prototype uses trusted Python execution and focused runtime contracts/tests.

### Make LangGraph the authoring and execution foundation

Deferred. LangGraph may be reconsidered if a demonstrated use case needs complex long-running graph scheduling/checkpointing. It is not a required dependency and does not replace CA Outcome, Evidence, Receipt, or Reconcile semantics.

### Put selection, contract, and procedure in one file

Rejected for the initial convention because Resolver should load and evaluate selection without importing Procedure code or initializing execution dependencies.

## Demo non-goals

No HA/clustering/distributed scheduling, production observability stack, multi-tenancy/complex RBAC platform, plugin marketplace, configuration center, deployment management, elaborate retry/compensation framework, Skill Studio, custom Compiler, LangGraph dependency, or YAML compatibility layer.

## Follow-up evidence required

Before describing this architecture as implemented, the repository must contain a runnable vertical slice and tests covering at least:

- input validation and selection with zero/one/multiple matches, exceptions and non-Boolean returns;
- Node registration, repeated invocation identity and exception outcomes;
- distinction between Check Verdicts and Execution Outcomes;
- `@check` marker enforcement: unmarked callables and `@node`/`@procedure` callables are rejected by stage APIs; decorator combinations fail binding; direct calls do not record Runtime Verdicts;
- Check result mapping: raised exception → `UNKNOWN`/`UNRESOLVED` (exit 3); `bool`, `None` or other non-`Verdict` return → invalid result/`FAILED` (exit 1); explicit `FAIL` → `FAILED`; explicit `UNKNOWN` → `UNRESOLVED`;
- all four stages, including an OK Operation with a FAIL or UNKNOWN Postcondition;
- success-gate invalidation: a later successful Observation invalidates earlier goal Postcondition PASS results; `ctx.succeed()` cannot succeed until goal checks are re-evaluated against the latest Observation epoch;
- preservation of UNKNOWN;
- Evidence provenance/verification boundary;
- Mutation Receipt binding, `mutation_key_fields` projection (schema defaults applied, undeclared extra fields rejected, RFC 8785 JCS canonicalization), duplicate `PENDING`/`COMMITTED`/`OUTCOME_UNKNOWN` behavior and all three Reconcile branches with a test-only in-memory Owner;
- explicit retry after reconciled `NOT_COMMITTED`, including fresh authorization, a new Receipt linked by `retry_of_receipt_ref`, and rejection of mismatched retry targets;
- CLI JSON result shape, diagnostic/error codes and exit codes 0/1/2/3, including one success fixture and one pre-run error fixture;
- `ca dispatch` selection through `when.py` and `ca run` direct Skill execution without loading `when.py`.

Skill-level deterministic tests should live beside each executable Skill under `tests/`; Runtime implementation tests stay in the Runtime repository's top-level `tests/`. Use the real Runtime entry path for Skill acceptance tests. Record whether each test uses a Mock Owner, a real Owner/Provider, or a real end-to-end ingress path; do not infer a higher evidence tier from pytest PASS.

Passing these tests validates only the covered behavior. A pytest PASS is not itself a CA Run `SUCCEEDED` Outcome, and it does not establish production readiness or sandboxing.
