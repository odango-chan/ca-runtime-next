# ADR 0002: Host-owned evidence and asynchronous continuation boundary

- **Status:** Superseded
- **Date:** 2026-12-03
- **Scope:** ca-runtime-next prototype

## Decision

The earlier proposal combined generic Runtime call/evidence semantics with application-specific callback correlation and transaction/session identity. That coupling does not belong in the Runtime package.

The Runtime boundary is now:

- Runtime models generic Invocation, Capability references, CallResult, ExecutionOutcome, EvidenceRef and Receipt metadata.
- Runtime validates the execution semantics of a bound Procedure and records the stages and outcomes it actually executes.
- Host / Provider integrations own authenticated ingress, domain identity, transaction correlation, asynchronous event validation, callback delivery, response obligations and reconciliation.
- Runtime does not define protocol-specific callback kinds, session scopes, transaction identifiers, message names or domain completion sequences.
- If a generic suspend/resume primitive is needed later, it must be designed independently of protocol and business event taxonomies, with generic tests and a clear Host ownership boundary.

## Consequences

- Domain-specific continuation code and tests must not live in `src/ca_runtime` or the Runtime core test suite.
- Runtime remains usable with a Fake Host and generic test Capabilities without importing any domain package.
- A successful Runtime test does not establish a production Host/Provider integration or an end-to-end business workflow.
