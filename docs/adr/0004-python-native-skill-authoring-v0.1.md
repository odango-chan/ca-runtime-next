# ADR 0004: Python-native Skill authoring v0.1

- **Status:** Proposed in PR #16; not accepted until independent design review
- **Date:** 2026-12-09
- **Scope:** Future Node-mode authoring contract for ca-runtime-next 0.x
- **Supersedes if accepted:** Conflicting authoring conventions in the prototype proposal ADR 0003 and the no-AST authoring boundary in ADR 0001, for the future v0.1 Node-mode API only

## Context

The repository contains two intentionally isolated proposals with incompatible authoring contracts:

- PR #15 implements an executable prototype using `@node(entry=True)`, explicit `ctx.use(..., bind="name")`, runtime Node output references and no AST/Graph IR.
- PR #16 proposes AST-derived assignment capture, a statically inferred entry Node, binding-level CFG analysis and canonical Predicate references.

Issue #13 asked that the earlier `@procedure` / `@node` / `@check` model be preserved unless design review changed it. PR #16 is that explicit design review; it must not silently rewrite accepted decisions or imply that the competing prototype was merged.

## Decision proposed

For the future v0.1 Node-mode authoring API:

1. Use top-level `@node` functions. Infer exactly one entry from the validated graph's unique zero-in-degree Node. Do not use `@node(entry=True)`.
2. Use `ctx.use(C.CAPABILITY, **keyword_arguments)` for both READ and MUTATION. Capture a result from one simple assignment through an AST transformation; no explicit `bind=` argument.
3. Use canonical `PredicateRef` values from a bound Predicate registry. Define `PredicateContract`, `PredicateEvidenceSlot`, `PredicateRegistry` and the separate Node-mode `NodeSkillContract`; do not expose `@check` or arbitrary Procedure-local predicate evaluators. Retain the existing `CallStatus`, `CommitState`, `Verdict` and `RunStatus` enum names and values.
4. Use ordinary `if / elif / else` and statically declared `ctx.next(node_name)` targets.
5. Lower `ctx.next()` and terminal calls to private return tokens from the current Node. Do not implement transfer with a `BaseException` signal. Reject `try`, `except`, `finally`, `with`, async, arbitrary helper calls and all syntax that can intercept or override the transfer.
6. Capture outputs in a Run-scoped, read-only Node namespace. Prove binding-level dominance for the exact assignment site, not only producer-Node dominance. Require `call_status is CallStatus.OK` before business output fields are read.
7. Keep Capability/Schema identity canonical. Derive argument validation, output typing, Evidence guarantees and Receipt policy from the bound contracts; do not add a second Schema source.
8. Preserve Host ownership of authorization, dispatch accounting, Owner proof, Receipt and Reconcile. `ctx.unknown()` is only a terminal UNRESOLVED marker. No Skill-side automatic retry is allowed.

The complete authoring signatures, AST grammar, status table, fixture pins and acceptance criteria are specified in `docs/design/python-native-skill-authoring-v0.1.md`.

## Relationship to earlier decisions

- ADR 0001 remains the accepted baseline for the original `run_procedure` prototype until this amendment is accepted. This proposal does not change `main`.
- ADR 0003 remains attached to the PR #15 prototype history. PR #15 remains OPEN / Draft and is not modified, closed, merged or automatically reused by this proposal.
- If ADR 0004 is accepted, PR #16 becomes the normative v0.1 authoring design for the next implementation slice. That supersedes only the conflicting authoring conventions for future Node-mode work; it does not invalidate PR #15's prototype evidence.
- The existing `run_procedure` prototype is not migrated or removed here. No compatibility adapter or dual authoring syntax is part of v0.1.
- This ADR does not modify ca-skills #105, the current YAML E2E, or any other repository.

## Consequences

- Python remains the visible authoring language, but the accepted syntax is a closed subset validated before execution.
- Static analysis is required for Node discovery, result capture, CFG construction, binding-level dominance and Schema-aware diagnostics.
- The control-transfer guarantee is defined by AST lowering to return tokens plus a grammar that excludes cleanup/exception interception constructs.
- The Predicate registry is a new explicit contract boundary; it must be resolved from canonical bound contracts and must not duplicate Assurance or Schema sources.
- Host remains the sole authority for mutation reconciliation. A verified NOT_COMMITTED outcome does not authorize an automatic retry; a retry requires a new explicitly requested and re-authorized Invocation with a linked Receipt.
- AST validation and resource limits are not a security sandbox. Only trusted Skill source may execute in-process; untrusted generated code requires a separate OS/process isolation design.
- MAS Create is a Fake Host acceptance fixture only. It is not Runtime business logic, real Owner/Provider integration, or current YAML E2E evidence.

## Acceptance before implementation

- The independent review of PR #16 resolves the conflicts with ADR 0001, ADR 0003, PR #15 and Issue #13.
- The exact public signatures and enum semantics are fixed.
- Immediate transfer, exception/context-manager rejection and binding-level dominance rules are testable and unambiguous.
- Predicate resolution, Evidence derivation and Host Reconcile responsibilities are explicit.
- MAS Create artifact pins and the exact 16-Node / 15-call acceptance baseline are independently checked.
- The AST allow/deny grammar and trusted-code boundary are documented.
- No Runtime implementation begins until the design is accepted and the user authorizes the implementation phase.
