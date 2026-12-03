# CA Runtime Next

**Python-native governed execution for Agent Skills — a lightweight technical prototype.**

CA Runtime Next explores a small Python runtime that can select a Skill through a Python function and execute its procedure through ordinary Python control flow, with explicit CA execution semantics.

> **Project status:** design-baseline stage. The package and CLI described below are target interfaces, not a released or currently installable implementation. Do not treat examples as proof that a feature is implemented.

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

The prototype aims to demonstrate four things:

1. A Skill can expose a small Python selection function.
2. A selected Skill can execute a Python procedure composed of named nodes.
3. The executed path enforces explicit stage and outcome rules: Precondition, Operation, Observation, Postcondition, Outcome, Evidence, Receipt, and Reconcile.
4. Protocol-specific behavior is supplied through providers and adapters rather than embedded in the Runtime core.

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
│   ├── test_transfer.py
│   └── fixtures/
├── evals/           # optional LLM/behavioral evaluations
│   └── ...
├── references/
└── assets/
~~~

General Agents use `SKILL.md` and its explicitly referenced resources. CA uses the `name` field in `SKILL.md` frontmatter as the Skill ID; it must be present and unique among installed Skills. The three Python entry modules are loaded by CA tooling. `@procedure`, `@node`, and `@check` are the three core authoring decorators; `@check` is used inside Procedure code and is not a separate entry module. Check functions may live in `procedure.py` or be imported from an optional helper module. The Runtime evaluates them only when passed to `ctx.precondition()` or `ctx.postcondition()`; it does not scan a `checks.py` file or directory. Create `scripts/tools/` or `scripts/lib/` only when needed. `checks.py` is not required and has no special loader convention.

An executable Skill should keep its deterministic tests in its own optional `tests/` directory. Write them as ordinary pytest functions using normal fixtures and parametrization; an optional `@pytest.mark.case_id("FT-001")` marker can retain an existing Case ID. This is a project convention, not a new Skill entry point or Case DSL. Test-only data belongs under `tests/fixtures/`. An optional `evals/` directory is for LLM/behavioral evaluation cases, not deterministic Runtime tests; it is not required for a Skill. Neither directory is loaded, scanned, or imported by Runtime. Run tests externally with pytest; pytest is a development/test dependency, never a Runtime dependency. Runtime's own unit and integration tests stay in the Runtime repository's top-level `tests/`.

Keep `tests/` and `evals/` in the Skill source repository/source package so contributors can reproduce its checks. A production Runtime bundle may omit these development-only directories without changing the Skill's runtime contract. Test code may read its fixtures; Procedure code remains subject to the Runtime trust and Host/Capability boundaries.

### Selection example

~~~python
def when(event) -> bool:
    return event.type == "file_transfer.start" and event.input is not None
~~~

The Host validates the request before projecting it to `SelectionEvent`. The [selection and binding rules](docs/architecture.md#21-selection-and-input-validation) describe typed input and explicit errors. The [thin Skill contract](docs/architecture.md#22-thin-skill-contract) references canonical Owner/Provider objects also used by the Procedure.

### Procedure example

~~~python
# scripts/procedure.py
from ca_runtime import Verdict, check, node, procedure
from demo_owner.capabilities import PREPARE_TRANSFER, READ_TRANSFER


@check
def ready(file_id):
    return Verdict.PASS if file_id else Verdict.FAIL


@check
def transfer_is_prepared(state):
    return Verdict.PASS if state.prepared else Verdict.FAIL


@node
def prepare_transfer(ctx):
    if ctx.precondition(ready, file_id=ctx.input.file_id) is not Verdict.PASS:
        return ctx.stop()
    attempted = ctx.operation(PREPARE_TRANSFER, file_id=ctx.input.file_id)
    if attempted.outcome.status != "OK":
        return ctx.stop()
    observed = ctx.observe(READ_TRANSFER, file_id=ctx.input.file_id)
    if observed.outcome.status != "OK":
        return ctx.stop()
    goal = ctx.postcondition(transfer_is_prepared, observation=observed)
    if goal is Verdict.PASS:
        return ctx.succeed()
    return ctx.stop()


@procedure
def main(ctx):
    return prepare_transfer(ctx)
~~~

`@check` is a lightweight marker required by both `ctx.precondition()` and `ctx.postcondition()`. Those APIs reject an unmarked callable, or one marked `@node`/`@procedure`, as `INVALID_CHECK_CALLABLE` and terminate the Run as `FAILED` (exit 1). The three core decorators are mutually exclusive; combining them on one callable fails binding. Calling a `@check` function directly is ordinary Python evaluation and records no Runtime Check Verdict. The marker does not prove purity or create a sandbox. A Check must return `Verdict.PASS`, `Verdict.FAIL`, or `Verdict.UNKNOWN`, never a Boolean. When evaluated through either stage API, if a Check raises, Runtime records `UNKNOWN` (`CHECK_EXCEPTION`) and the Run becomes `UNRESOLVED` (exit 3). If it returns `bool`, `None`, or any other non-`Verdict` value, Runtime records `INVALID_CHECK_RESULT` and the Run becomes `FAILED` (exit 1). `Verdict.FAIL` yields `FAILED` (exit 1); `Verdict.UNKNOWN` yields `UNRESOLVED` (exit 3); only `PASS` continues. This target example assumes `READ_TRANSFER` supplies Host-verified facts about the transfer. For example, passing `plain_function` to `ctx.postcondition(plain_function, observation=observed)` is invalid even if it returns a `Verdict`: the callable lacks the `@check` marker, so the Run fails with `INVALID_CHECK_CALLABLE` (exit 1). See the [stage API and success gate](docs/architecture.md#4-four-execution-stages).

## Runtime boundaries

- **Resolver:** discovers candidate Skills and evaluates `when()`.
- **Execution Runtime:** invokes `@procedure`, records `@node` lifecycle, evaluates `@check` functions through the stage APIs, and exposes the four execution stages.
- **Host:** owns Invocation handling, validated input projections, authorization, Evidence/Receipt boundaries, reconciliation coordination, and response obligations.
- **Capability / Provider:** exposes stable Capability identities and implements their Callable behavior.
- **Transport:** provides protocol transport such as HTTP/2.
- **SBI Provider:** maps 3GPP SBI operations using their source OpenAPI contracts and a Transport implementation.
- **Codec Provider:** handles NAS/NGAP encoding and decoding through codec-specific result contracts; NAS/NGAP are not represented as OpenAPI.
- **Ingress Plugin:** adapts inbound interfaces, for example the AMF-specific `ca-ngc-plugin` route, into a Host Invocation.

Procedure calls travel through ExecutionContext, HostPort and then Provider/Owner. A Skill declares which Capability objects it requires. It does not redefine Provider-owned Capability contracts. Skill-local Tools remain distinct from shared Capabilities; **every external side effect** initiated by Skill code must be represented by a declared Capability and go through the Host/Capability boundary. Host applies authorization, ownership, Evidence and Receipt rules as applicable; Skill code has no direct network, filesystem or subprocess escape hatch.

A bound Procedure resolves a declared canonical reference with
`ctx.capability("owner.capability.id")`; the resolver is scoped to that
SkillContract and cannot discover or grant additional capabilities.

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

~~~bash
ca dispatch ./skills --input request.json [--retry-of-receipt <receipt-ref>]
ca run ./skills/file-transfer --input request.json [--retry-of-receipt <receipt-ref>]
~~~

`dispatch` evaluates candidate `when.py` files; `run` targets the named Skill directly and does not load `when.py`. Both are target commands, not implemented CLI features. The optional retry flag is Host Invocation metadata, not Skill input. See the [CLI contract](docs/architecture.md#7-cli-target) for the JSON result shape, error codes and exit-code mapping.

## Demo scope and non-goals

This is a **demo / technical prototype**, not a production Runtime platform.

In scope for the first useful vertical slice:

- local Python execution of trusted Skill code;
- a minimal Resolver and Procedure/Node lifecycle;
- the four CA stages and explicit Outcomes;
- minimal Evidence and Mutation Receipt/Reconcile boundaries;
- a small CLI;
- basic structured execution records;
- focused automated tests and one reproducible end-to-end example. Runtime tests live in the Runtime repository's top-level `tests/`; executable Skills keep their own tests beside the Skill. An in-memory Owner is a test fixture only. pytest is used by development/test workflows, not imported by Runtime.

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
| Governance baseline | In progress |
| Python Skill authoring convention | Design baseline |
| Resolver and `when()` | Not implemented |
| `@procedure` / `@node` / `@check` Runtime | Not implemented |
| Host / Evidence / Receipt integration | Not implemented |
| HTTP/2 / SBI / NAS / NGAP adapters | Not implemented |
| CLI | Not implemented |
| Runnable vertical slice | Not implemented |

Status labels are intentional: **Not implemented**, **Partial**, and **Verified** must not be conflated.

## Contributing

Read [GOVERNANCE.md](GOVERNANCE.md) and [the architecture baseline](docs/architecture.md) before proposing implementation changes. Substantive semantic or public-API changes require an Issue, an ADR when they alter an architectural decision, tests, and independent review. Pull requests remain unmerged until required checks and review pass and the user explicitly authorizes merging.
