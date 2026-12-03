# CA Runtime Next

**Python-native governed execution for Agent Skills — a lightweight technical prototype.**

CA Runtime Next executes an already selected and bound Skill Procedure through ordinary Python control flow, with explicit CA execution semantics. Skill discovery, ingress validation and protocol-specific integrations are outside the Runtime core.

> **Project status:** working prototype implementation. The Runtime package is installable from source for development and its core execution APIs are covered by automated tests. There is no published release, production Host/Provider integration, CLI, Resolver, or OS-level sandbox.

## Local development

Install uv 0.13.6 and run the checks from the repository root. uv uses Python 3.11 by default for this project and installs the tools from the tracked lockfile.

~~~sh
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest
~~~

Apply Ruff formatting with `uv run --no-sync ruff format .`. If you change dependencies, regenerate `uv.lock` with `uv lock` and commit it with `pyproject.toml`.

## Project intent

The prototype demonstrates four things:

1. A bound Skill can expose a Python `procedure.py` entry point composed of named Nodes.
2. Runtime executes ordinary Python control flow while recording Node lifecycle.
3. The executed path enforces explicit stage and outcome rules: Precondition, Operation, Observation, Postcondition, Outcome, Evidence, Receipt, and Reconcile.
4. External effects are requested through the HostPort / Capability boundary; protocol implementations remain outside Runtime core.

This repository is intentionally independent during prototyping. Once the design and implementation stabilize, its architecture and integration decisions can be incorporated into `ca-agent-next`, the central CA design and governance repository.

## Skill layout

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

General Agents use `SKILL.md` and its explicitly referenced resources. CA uses the `name` field in `SKILL.md` frontmatter as the Skill ID; it must be present and unique among installed Skills. The three Python entry modules belong to the Skill package convention. A Resolver outside Runtime may load `when.py`; the Host binds the Contract; Runtime executes `procedure.py` only after receiving an already selected and bound Skill. `@procedure`, `@node`, and `@check` are the three core authoring decorators; `@check` is used inside Procedure code and is not a separate entry module. Check functions may live in `procedure.py` or be imported from an optional helper module. The Runtime evaluates them only when passed to `ctx.precondition()` or `ctx.postcondition()`; it does not scan a `checks.py` file or directory. Create `scripts/tools/` or `scripts/lib/` only when needed. `checks.py` is not required and has no special loader convention.

An executable Skill should keep its deterministic tests in its own optional `tests/` directory. Write them as ordinary pytest functions using normal fixtures and parametrization; an optional `@pytest.mark.case_id("EX-001")` marker can retain an existing Case ID. This is a project convention, not a new Skill entry point or Case DSL. Test-only data belongs under `tests/fixtures/`. An optional `evals/` directory is for LLM/behavioral evaluation cases, not deterministic Runtime tests; it is not required for a Skill. Neither directory is loaded, scanned, or imported by Runtime. Run tests externally with pytest; pytest is a development/test dependency, never a Runtime dependency. Runtime's own unit and integration tests stay in the Runtime repository's top-level `tests/`.

Keep `tests/` and `evals/` in the Skill source repository/source package so contributors can reproduce its checks. A production Runtime bundle may omit these development-only directories without changing the Skill's runtime contract. Test code may read its fixtures; Procedure code remains subject to the Runtime trust and Host/Capability boundaries.

### Selection boundary

Skill selection is outside Runtime. A Host/Resolver validates ingress, evaluates any Skill selection rule such as `when.py`, and supplies one already selected Skill with a typed Invocation and bound Contract. Runtime does not load `when.py`, inspect protocol event names, or choose among Skills.

### Procedure example

~~~python
# scripts/procedure.py
from ca_runtime import Verdict, check, node, procedure
from demo_owner.capabilities import PREPARE_WORK_ITEM, READ_WORK_ITEM


@check
def ready(item_id):
    return Verdict.PASS if item_id else Verdict.FAIL


@check
def work_item_is_prepared(state):
    return Verdict.PASS if state.prepared else Verdict.FAIL


@node
def prepare_work_item(ctx):
    if ctx.precondition(ready, item_id=ctx.input.item_id) is not Verdict.PASS:
        return ctx.stop()
    attempted = ctx.operation(PREPARE_WORK_ITEM, item_id=ctx.input.item_id)
    if attempted.outcome.status != "OK":
        return ctx.stop()
    observed = ctx.observe(READ_WORK_ITEM, item_id=ctx.input.item_id)
    if observed.outcome.status != "OK":
        return ctx.stop()
    goal = ctx.postcondition(work_item_is_prepared, observation=observed)
    if goal is Verdict.PASS:
        return ctx.succeed()
    return ctx.stop()


@procedure
def main(ctx):
    return prepare_work_item(ctx)
~~~

`@check` is a lightweight marker required by both `ctx.precondition()` and `ctx.postcondition()`. Those APIs reject an unmarked callable, or one marked `@node`/`@procedure`, as `INVALID_CHECK_CALLABLE` and terminate the Run as `FAILED` (exit 1). The three core decorators are mutually exclusive; combining them on one callable fails binding. Calling a `@check` function directly is ordinary Python evaluation and records no Runtime Check Verdict. The marker does not prove purity or create a sandbox. A Check must return `Verdict.PASS`, `Verdict.FAIL`, or `Verdict.UNKNOWN`, never a Boolean. When evaluated through either stage API, if a Check raises, Runtime records `UNKNOWN` (`CHECK_EXCEPTION`) and the Run becomes `UNRESOLVED` (exit 3). If it returns `bool`, `None`, or any other non-`Verdict` value, Runtime records `INVALID_CHECK_RESULT` and the Run becomes `FAILED` (exit 1). `Verdict.FAIL` yields `FAILED` (exit 1); `Verdict.UNKNOWN` yields `UNRESOLVED` (exit 3); only `PASS` continues. This target example assumes `READ_WORK_ITEM` supplies Host-verified facts about the work item. For example, passing `plain_function` to `ctx.postcondition(plain_function, observation=observed)` is invalid even if it returns a `Verdict`: the callable lacks the `@check` marker, so the Run fails with `INVALID_CHECK_CALLABLE` (exit 1). See the [stage API and success gate](docs/architecture.md#4-four-execution-stages).

## Runtime boundaries

- **Host / Invocation adapter:** authenticates and validates inbound requests, and supplies an immutable Invocation, opaque subject reference, action budget and response obligations.
- **Resolver (external):** selects one Skill before Runtime is invoked; it is not part of this package.
- **Execution Runtime:** executes the bound `@procedure`, records `@node` lifecycle, evaluates `@check` functions through stage APIs, and enforces the four execution stages.
- **Capability / Provider:** exposes canonical Capability identities and implements their Callable behavior.
- **HostPort:** the only supported route from Procedure code to external operations; Host handles authorization, schema validation, Evidence, Receipt, reconciliation and dispatch.
- **External adapters:** network transport, protocol codecs, ingress and asynchronous event correlation are owned by Host/Provider integrations. Runtime contains no protocol-specific implementation or callback taxonomy.

Procedure calls travel through ExecutionContext, HostPort and then Provider/Owner. A Skill declares which Capability objects it requires. It does not redefine Provider-owned Capability contracts. Skill-local Tools remain distinct from shared Capabilities. Runtime exposes no network, filesystem or subprocess API, but Python currently runs with process privileges and is not sandboxed; this is an authoring boundary, not a security barrier. Only trusted Procedure code may be executed until a real OS-level isolation boundary exists.

## Core semantic requirements

The prototype enforces these execution rules:

- **Precondition** checks whether an operation may begin.
- **Operation** invokes a declared Capability through the Host.
- **Observation** obtains actual state or execution facts; it is not merely another predicate.
- **Postcondition** evaluates whether the intended result has been achieved.
- `@check` declares a deterministic check callable. Precondition and Postcondition evaluate it and return `PASS`, `FAIL`, or `UNKNOWN`; Observation obtains facts and is not itself a Check. Execution Outcomes are a separate concept.
- `UNKNOWN` must never be silently converted to `PASS` or ordinary `FAILED`.
- Evidence must retain provenance and be verified at the appropriate Host/Owner boundary; procedure code cannot self-certify evidence.
- Mutations produce or reference a Receipt. An `OUTCOME_UNKNOWN` mutation must be reconciled before any retry. Only a reconciled `NOT_COMMITTED` effect may be retried, through a new explicitly requested and re-authorized Invocation that creates a new Receipt linked to the original.

Not every Node needs all four stages. Every successful Host-verified Observation creates a new observation epoch and invalidates all earlier goal Postcondition results, just as a later Operation does. To succeed, the Run requires at least one goal Postcondition evaluated against the latest successful Observation epoch; every goal check in that epoch must be `PASS`, and no later Operation or successful Observation may occur before termination. If a new successful Observation occurs after a Postcondition `PASS`, `ctx.succeed()` without re-evaluating the goal checks against that latest Observation is rejected as `FAILED` (`STALE_GOAL_CHECK`, exit 1).

## Running the prototype

The intended direct Runtime command is:

~~~bash
ca run ./skills/sample-work-item --input request.json [--retry-of-receipt <receipt-ref>]
~~~

This CLI is a target interface and is not implemented. It assumes a caller has already selected the Skill and validated the request. Skill discovery and `when.py` evaluation are external to Runtime.

## Demo scope and non-goals

This is a **demo / technical prototype**, not a production Runtime platform.

In scope for the current prototype:

- local Python execution of trusted, already-bound Skill code;
- Procedure / Node lifecycle and the four CA execution stages;
- explicit Capability calls through HostPort;
- generic Outcome, Evidence, Mutation Receipt and Reconcile contracts;
- structured Run records and focused unit/integration tests using a Fake Host.

Explicitly out of scope unless a concrete demo requirement proves otherwise:

- high availability, clustering, or distributed scheduling;
- a production observability, metrics, or distributed tracing stack;
- multi-tenancy or a complex RBAC platform;
- a plugin marketplace or elaborate dynamic discovery service;
- a configuration center or deployment-management platform;
- elaborate retry/compensation orchestration;
- speculative abstraction layers built only for hypothetical future use;
- Skill Studio integration;
- a custom Compiler or Python AST frontend;
- a LangGraph dependency;
- a YAML Procedure implementation or legacy YAML compatibility layer.

These exclusions do **not** relax the core semantic requirements above.

## Trust and execution model

Trusted Skill entry modules and their imports must be side-effect-free at load time. At execution, Skill code and local helpers may use only pure computation on explicit inputs and the documented Runtime API. Direct filesystem reads or writes, network, subprocesses, ambient clock and randomness, and mutable global state are outside the authoring contract. Route required external facts and effects through an authorized Host Capability. Review and focused tests check this convention. Python code runs with process privileges, without a sandbox or a static proof of conformance, determinism, or path coverage.

## Compatibility boundary

The Python prototype is a separate authoring and selection convention. It evaluates dynamic paths and is not equivalent to the CA-SL 1.6.0 static DAG. See the [compatibility boundary](docs/architecture.md#10-relationship-to-ca-sl-160-and-ca-agent-next).

## Development status

| Area | Status |
|---|---|
| Python Procedure / Node Runtime | Implemented prototype |
| Precondition / Operation / Observation / Postcondition | Implemented prototype |
| Capability / HostPort abstraction | Implemented prototype; production Host binding not implemented |
| Action budget and failure routing | Implemented prototype |
| Evidence / Receipt / Reconcile boundary | Runtime contract and Fake Host tests; production integration not implemented |
| Resolver / Skill selection / `when()` | Outside Runtime; not implemented here |
| Network transport / protocol codecs / ingress | Outside Runtime; not implemented here |
| CLI | Not implemented |
| OS-level sandbox for untrusted Python | Not implemented; do not execute untrusted generated code |
| Live production end-to-end integration | Not run |

Status labels are intentional: **Not implemented**, **Partial**, and **Verified** must not be conflated.

## Contributing

Read [GOVERNANCE.md](GOVERNANCE.md) and [the architecture baseline](docs/architecture.md) before proposing implementation changes. Substantive semantic or public-API changes require an Issue, an ADR when they alter an architectural decision, tests, and independent review. Pull requests remain unmerged until required checks and review pass and the user explicitly authorizes merging.
