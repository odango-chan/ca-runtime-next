# CA Runtime Next

**Python-native deterministic execution for Agent Skills — a lightweight technical prototype.**

CA Runtime Next explores a small Python runtime that can select a Skill through a Python function and execute its deterministic procedure through ordinary Python control flow, with explicit CA execution semantics.

> **Project status:** design-baseline stage. The package and CLI described below are target interfaces, not a released or currently installable implementation. Do not treat examples as proof that a feature is implemented.

## Project intent

The prototype aims to demonstrate four things:

1. A Skill can expose a small Python selection function.
2. A selected Skill can execute a Python procedure composed of named nodes.
3. Runtime boundaries preserve CA semantics: Precondition, Operation, Observation, Postcondition, Outcome, Evidence, Receipt, and Reconcile.
4. Protocol-specific behavior is supplied through providers and adapters rather than embedded in the Runtime core.

This repository is intentionally independent during prototyping. Once the design and implementation stabilize, its architecture and integration decisions can be incorporated into `ca-agent-next`, the central CA design and governance repository.

## Skill layout

The authoring convention follows the familiar Agent Skill layout: a top-level `SKILL.md` plus optional resources. CA-specific Python entry points live under `scripts/` rather than introducing a new root-level Skill format.

~~~text
my-skill/
├── SKILL.md
├── scripts/
│   ├── when.py
│   ├── contract.py
│   ├── procedure.py
│   ├── checks.py          # optional shared checks
│   ├── tools/             # optional Skill-local tools
│   │   └── ...
│   └── lib/               # optional reusable helpers
│       └── ...
├── references/            # optional
└── assets/                # optional
~~~

| File or directory | Responsibility |
|---|---|
| `SKILL.md` | Human-readable Skill description and usage guidance; remains useful to non-CA LLMs |
| `scripts/when.py` | Pure Skill-selection function used by the CA Resolver |
| `scripts/contract.py` | Declarative Skill contract: input/output types and required Capability references |
| `scripts/procedure.py` | Executable procedure using `@procedure`, `@node`, and normal Python control flow |
| `scripts/checks.py` | Optional reusable check functions |
| `scripts/tools/` | Optional tools local to this Skill |
| `scripts/lib/` | Optional ordinary Python helpers |

The `tools/` and `lib/` directories are optional. Do not create empty directory layers just to satisfy a template.

### Selection example

~~~python
# scripts/when.py

def when(event) -> bool:
    return (
        event.intent == "file_transfer"
        and event.operation == "start"
    )
~~~

The Resolver calls `when(event)` using a Host-validated event projection. It must not call Tools, Capabilities, Providers, or Codecs. A selection exception is a selection error, not an implicit non-match.

### Procedure example

~~~python
# scripts/procedure.py

from ca_runtime import node, procedure

@node
def prepare_transfer(ctx):
    return ctx.operation(
        PREPARE_TRANSFER,
        file_id=ctx.input.file_id,
    )

@procedure
def main(ctx):
    prepared = prepare_transfer(ctx)
    if not prepared.succeeded:
        return ctx.resolve(prepared)
    return ctx.outcome.succeeded()
~~~

This illustrates the intended authoring style only. The decorators and Runtime API are not yet implemented in this repository.

## Runtime boundaries

- **Resolver:** discovers candidate Skills and evaluates `when()`.
- **Execution Runtime:** invokes `@procedure` and `@node`, records node lifecycle, and exposes the four execution stages.
- **Host:** owns Invocation handling, validated input projections, authorization, Evidence/Receipt boundaries, reconciliation coordination, and response obligations.
- **Capability / Provider:** exposes stable Capability identities and implements their Callable behavior.
- **Transport:** provides protocol transport such as HTTP/2.
- **SBI Provider:** maps 3GPP SBI operations using their source OpenAPI contracts and a Transport implementation.
- **Codec Provider:** handles NAS/NGAP encoding and decoding through codec-specific result contracts; NAS/NGAP are not represented as OpenAPI.
- **Ingress Plugin:** adapts inbound interfaces, for example the AMF-specific `ca-ngc-plugin` route, into a Host Invocation.

A Skill declares which Capability objects it requires. It does not redefine Provider-owned Capability contracts. Skill-local Tools remain distinct from shared Capabilities; external side effects that require authorization, ownership, Evidence, or Receipt handling must go through the Host/Capability boundary.

## Core semantic requirements

The prototype may be small, but it must not erase CA's execution semantics:

- **Precondition** checks whether an operation may begin.
- **Operation** invokes a declared Capability or other explicitly governed action.
- **Observation** obtains actual state or execution facts; it is not merely another predicate.
- **Postcondition** evaluates whether the intended result has been achieved.
- Check verdicts distinguish `PASS`, `FAIL`, and `UNKNOWN`. Execution Outcomes are a separate concept.
- `UNKNOWN` must never be silently converted to `PASS` or ordinary `FAILED`.
- Evidence must retain provenance and be verified at the appropriate Host/Owner boundary; procedure code cannot self-certify evidence.
- Mutations produce or reference a Receipt. An `OUTCOME_UNKNOWN` mutation must be reconciled before any retry.

Not every Node needs all four stages. The stages are semantically distinct; do not invent an Observation when the real procedure has none.

## Running the prototype

The intended CLI shape is:

~~~bash
ca dispatch ./skills --input request.json
ca run ./skills/file-transfer/scripts/procedure.py --input request.json
~~~

- `ca dispatch` evaluates candidate Skills and requires an unambiguous match.
- `ca run` executes a specifically selected Procedure without Skill discovery.

**These commands are design targets, not currently available commands.** Do not publish installation instructions or claim a runnable release until the package, entry points, and tests actually exist.

## Demo scope and non-goals

This is a **demo / technical prototype**, not a production Runtime platform.

In scope for the first useful vertical slice:

- local Python execution of trusted Skill code;
- a minimal Resolver and Procedure/Node lifecycle;
- the four CA stages and explicit Outcomes;
- minimal Evidence and Mutation Receipt/Reconcile boundaries;
- a small CLI;
- basic structured execution records;
- focused automated tests and one reproducible end-to-end example.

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

Python Skill files are executable trusted code. Importing a Python module can execute top-level statements. The initial prototype is therefore **trusted-code-only** and is **not a sandbox**. Keep module imports and `when()` side-effect-free by convention and tests. Do not load untrusted third-party Skill code and do not claim isolation or sandbox guarantees.

## Compatibility boundary

The Python Skill convention in this repository is a new prototype direction. It does not silently change, replace, or migrate the existing CA-SL 1.6.0 YAML contract semantics. Any future compatibility or migration work requires a separate, explicit decision.

## Development status

| Area | Status |
|---|---|
| Governance baseline | In progress |
| Python Skill authoring convention | Design baseline |
| Resolver and `when()` | Not implemented |
| `@procedure` / `@node` Runtime | Not implemented |
| Host / Evidence / Receipt integration | Not implemented |
| HTTP/2 / SBI / NAS / NGAP adapters | Not implemented |
| CLI | Not implemented |
| Runnable vertical slice | Not implemented |

Status labels are intentional: **Not implemented**, **Partial**, and **Verified** must not be conflated.

## Contributing

Read [GOVERNANCE.md](GOVERNANCE.md) and [the architecture baseline](docs/architecture.md) before proposing implementation changes. Substantive semantic or public-API changes require an Issue, an ADR when they alter an architectural decision, tests, and independent review. Pull requests remain unmerged until required checks and review pass and the user explicitly authorizes merging.
