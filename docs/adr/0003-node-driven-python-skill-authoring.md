# ADR 0003: Node-driven Python Skill authoring

- **Status:** Proposed in PR; isolated prototype only
- **Date:** 2026-12-09
- **Scope:** ca-runtime-next 0.x next-stage experiment

## Context

The current Python prototype uses a bound `@procedure` function that calls `@node` functions and explicitly returns an `ExecutionOutcome`. The next authoring experiment aims to make the Node itself the unit of control flow while keeping Capability calls, Evidence, Receipt, Reconcile and the Host boundary unchanged.

This experiment is authorized as an isolated branch while the CA-SL 1.6.0 YAML E2E remains in progress. It does not change `main`, does not enter the current E2E, and is not eligible for merge or integration until the sequencing prerequisite in ca-agent-next#197 is satisfied.

## Decision

### Node declaration and entry

- A Skill module declares Nodes with `@node`.
- Exactly one module-level Node is marked `@node(entry=True)`.
- `run_nodes(module, ...)` discovers those declared Node references from the imported module namespace and starts at the unique entry.
- A Node must transfer control with `ctx.next(target)` or terminate the Run. Returning normally is an error (`NODE_RETURNED_WITHOUT_TRANSFER`).
- A Node may transfer only to another Node declared in the same Skill module.

### Unified Capability invocation and output binding

- Every Capability is invoked through `ctx.use(capability, bind="name", **arguments)`.
- Runtime selects the existing READ Observation or MUTATION Operation stage from the canonical Capability contract; authors do not choose between separate `observe` and `operation` methods.
- `bind` is required. The returned `UseResult` exposes framework status as `.call_status`, the complete call as `.call_result`, and a defensive copy of the output as `.output`.
- Business fields remain unambiguous: for example, `decoded.call_status` is the Runtime call status while `decoded.status` is the decoded protocol status.
- The bound result is available later in the same Run as `decode_n1.decoded.field`. Node outputs are Run-scoped and never persist between Invocations.

The explicit `bind` name is intentional. ADR 0001 defers a Python AST frontend and static Graph IR. Runtime does not inspect local variable assignments or infer aliases from source text.

### Control transfer and terminal behavior

- `ctx.next(target)` raises a private control-transfer signal derived from `BaseException`; the Node Runner catches it and starts the target Node. Python statements after `ctx.next` are not executed.
- In Node mode, `ctx.succeed()`, `ctx.fail()`, `ctx.unknown()` and `ctx.stop()` are terminal transfers. They cannot fall through to subsequent statements.
- The existing HostPort, action-budget, call-status, Evidence, Mutation/Receipt and Goal-success validation remain authoritative and unchanged.
- The private transfer signals are implementation details, not an exception-handling API for Skill authors.

### Static analysis boundary

- This prototype records the actual Node execution path.
- It does not build a static control-flow graph, infer branch edges, emit a Graph IR, generate `.pyi` files, or claim static branch coverage.
- A future editor may visualize recorded execution traces. A full static graph authoring experience requires a separate design decision and must not be smuggled into this prototype as an AST compiler.

## Consequences

- The author writes ordinary Python `if / elif / else` and explicit `ctx.next` transfers.
- Control flow and data flow are distinct: `ctx.next` selects the next Node; `node_name.bind_name.field` reads a prior call result.
- One Capability API covers READ and MUTATION while preserving the existing Host-governed stage semantics.
- The Runtime remains domain-neutral. MAS names, NAS semantics and 5GC lifecycle behavior belong in a Skill fixture, not in Runtime core.
- Trusted Python is still not a sandbox. AST restrictions, import restrictions or the use of `BaseException` do not provide process isolation.

## Acceptance for this prototype

- A module with one `@node(entry=True)` and multiple `@node` declarations can be discovered without an AST frontend.
- `ctx.use` routes READ and MUTATION through the existing governed stages.
- A named output can be read from a later Node using `node_name.bind_name.field`.
- `call_status` cannot be confused with a business output field named `status`.
- `ctx.next` and terminal calls do not execute statements that follow them.
- UNKNOWN, DENIED, Mutation Receipt and action-budget semantics are preserved.
- Tests use a Fake Host and make no claim of real Owner/Provider or E2E integration.
- Existing `run_procedure` tests and semantics remain unchanged in this isolated prototype PR.
