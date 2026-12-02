# ADR 0001: Python-native Skill selection and execution

- **Status:** Accepted for the prototype baseline
- **Date:** 2026-12-02
- **Scope:** ca-runtime-next 0.x prototype only

## Context

The existing CA work has deterministic execution semantics expressed through a structured contract/procedure model. For an independently openable prototype, the authoring experience should be easier to read and execute without first building a new language toolchain.

The prototype is also intended to be understandable to the broader Agent Skill ecosystem. A top-level `SKILL.md` and familiar `scripts/` directory should remain usable outside CA; CA-specific entry points should be optional conventions rather than a replacement Skill format.

The first release is a Demo, not a production platform. It should validate the CA semantics with minimal implementation and avoid unnecessary production DFX.

## Decision

Adopt a Python-native authoring convention:

- `SKILL.md` remains the human-readable Skill entry point.
- `scripts/when.py` exports a plain `when(event) -> bool` selection function.
- `scripts/contract.py` declares Skill input/output types and references to canonical Capability objects.
- `scripts/procedure.py` defines the executable Procedure with `@procedure` and independently recorded Nodes with `@node`.
- Optional `scripts/checks.py`, `scripts/tools/`, and `scripts/lib/` contain reusable checks, Skill-local tools, and helpers.
- Node identity defaults to the Skill/Procedure/function qualified name; authors do not have to repeat string IDs.
- Normal Python calls and control flow define the executed path. The Runtime records the path actually taken.

The Runtime is a small set of cooperating responsibilities:

- Resolver evaluates `when()` on Host-validated event data.
- Execution Runtime runs the Procedure and Node lifecycle.
- Host owns Invocation, authorization, Evidence/Receipt boundaries, reconciliation coordination, and response obligations.
- Capability/Provider interfaces expose governed external operations.
- Transport, SBI, Codec, and Ingress implementations remain separate extension boundaries.

Preserve the CA semantics: Precondition, Operation, Observation, Postcondition; explicit check verdicts and execution Outcomes including UNKNOWN; Evidence provenance/verification; Mutation Receipt; and Reconcile-before-retry.

## Consequences

### Positive

- Skill authors use familiar Python syntax and can run a Procedure directly through a small CLI once implemented.
- Selection and execution are separate files and lifecycle phases.
- No custom Compiler, Python AST frontend, Graph IR, or mandatory LangGraph dependency is needed for the first Demo.
- Protocol-specific dependencies do not inflate the Runtime core.
- The same Skill can retain a general `SKILL.md` for non-CA LLMs.

### Trade-offs and constraints

- Python module import executes code. The prototype is trusted-code-only and is not a sandbox.
- Without a static Compiler/Graph IR, the prototype does not provide whole-program static path analysis. It records the actual runtime path.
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

- selection: zero/one/multiple matches and selection exceptions;
- Node lifecycle and default Node identity;
- distinction between check verdicts and execution Outcomes;
- Precondition/Operation/Observation/Postcondition boundaries;
- preservation of UNKNOWN;
- Evidence provenance/verification boundary;
- Mutation Receipt and Reconcile-before-retry behavior;
- CLI direct-run and dispatch behavior.

Passing these tests validates only the covered behavior. It does not establish production readiness or sandboxing.
