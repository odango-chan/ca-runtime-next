# Repository Governance

## 1. Project character

CA Runtime Next is a **0.x demo / technical prototype**. Governance exists to protect semantic correctness and keep the main branch usable; it must not become a heavyweight process that slows experimentation.

The project is not currently a production Runtime platform. Prefer the smallest implementation that demonstrates a real CA behavior end to end.

## 2. Branch and change workflow

- Keep `main` in a usable, reviewable state.
- Make substantive changes on a focused feature or documentation branch.
- Use a Pull Request for substantive changes. Do not develop directly on `main`.
- Track substantive features, semantic changes, and non-trivial fixes with an Issue. Trivial spelling or formatting fixes do not require a separate Issue.
- Keep PRs small enough to review. Split unrelated work rather than combining it into a broad refactor.
- Do not merge a PR until required checks pass, required review is complete, and the user has explicitly authorized the merge.
- A self-review by the PR author does not count as independent review for substantive Runtime or semantic changes.

Recommended repository settings: require PRs for `main`, require applicable CI checks, require conversation resolution, and disallow force-pushes to `main`. These are recommendations; do not claim the settings are enabled unless they have been verified in GitHub.

## 3. Issues and architecture decisions

Create an Issue for work that changes behavior, public APIs, execution semantics, package boundaries, protocol integration, or the demo's supported scope.

Record an Architecture Decision Record (ADR) when a decision materially affects one or more of:

- public Python authoring APIs;
- Resolver or Procedure execution semantics;
- Outcome, Evidence, Receipt, or Reconcile guarantees;
- trust/security boundaries;
- Capability, Provider, Transport, Codec, or Ingress boundaries;
- package or repository boundaries.

An ADR should be short: context, decision, consequences, and alternatives considered. Do not create an ADR for routine implementation details.

## 4. Pull Request acceptance

Every substantive PR must state:

1. **Scope:** what changes and what is deliberately not changed.
2. **Acceptance criteria:** observable conditions for completion.
3. **Implementation status:** Not implemented, Partial, or Verified for relevant items.
4. **Tests and evidence:** exact commands and actual results; include reproducible evidence for semantic behavior.
5. **Known limitations:** unresolved cases, unsupported paths, and any assumptions.

Reviewers must be able to trace changed behavior to tests or other concrete evidence. A green CI result does not prove semantics that the tests do not exercise.

## 5. Implementation integrity — hard requirements

The following are not acceptable:

- empty functions, placeholder returns, or hard-coded mock results presented as working behavior;
- a Demo that only prints expected output while bypassing the real execution path;
- silently converting `UNKNOWN` to `PASS`, `FAIL`, or ordinary `FAILED`;
- allowing Procedure code to bypass Host authorization for governed external side effects;
- retrying a Mutation with `OUTCOME_UNKNOWN` before Receipt-based reconciliation;
- treating Observation as synonymous with a Boolean check or Postcondition;
- accepting self-authored Evidence as independently verified Evidence;
- claiming a Provider, protocol adapter, CLI command, or end-to-end flow is implemented without a runnable test or reproducible evidence.

Mocks and fakes may be used in isolated unit tests when clearly identified. They must not be presented as real Provider integration or end-to-end evidence.

## 6. Semantic invariants

The following CA semantics are mandatory even in the smallest Demo:

- Keep **Precondition**, **Operation**, **Observation**, and **Postcondition** distinct.
- Check verdicts include `PASS`, `FAIL`, and `UNKNOWN`; execution Outcomes are a separate type/concept.
- Preserve uncertainty. Unknown facts or uncertain execution results do not become success by default.
- Evidence retains provenance and is verified at the appropriate Host/Owner boundary.
- Mutating Operations must produce or reference a Receipt.
- A Mutation with `OUTCOME_UNKNOWN` must be reconciled before any retry.
- Capability identity and its Callable contract are Provider/Catalog-owned; a Skill declares a dependency rather than inventing a duplicate identity.
- Protocol decoding does not become a Skill-selection shortcut: `when()` sees only Host-validated selection inputs and does not call a Codec or external Tool.

Not every Node is required to contain all four stages. Implement only the stages the real operation requires, without collapsing their meanings.

## 7. Demo scope: avoid unnecessary DFX

The project must not accumulate production DFX merely because it may be useful in a future deployment. Add a production concern only when a concrete, reproducible Demo requirement needs it.

Explicit non-goals for the initial prototype:

- high availability, clustering, and distributed scheduling;
- production observability, metrics platforms, and distributed tracing infrastructure;
- multi-tenancy and a complex RBAC/security administration platform;
- plugin marketplaces and elaborate dynamic discovery services;
- configuration centers and deployment-management systems;
- elaborate retry, compensation, and orchestration frameworks;
- speculative abstractions, generic frameworks, or extension points without a current use case;
- Skill Studio;
- a custom Compiler, Python AST frontend, or Graph IR;
- LangGraph as a required dependency;
- YAML Procedure support or compatibility/migration machinery.

Keep the initial implementation to local execution, a small CLI, basic structured execution records, focused tests, and a real vertical example.

## 8. Trust boundary

The prototype executes trusted Python code. Python module import can execute top-level statements; decorators do not create a sandbox. The initial project does not promise isolation for untrusted Skills, third-party code, or hostile dependencies.

Keep `when.py` pure and side-effect-free by convention and tests. It may evaluate only the Host-validated event projection. It must not call Tools, Capabilities, Providers, or Codecs. An exception during selection is a selection error, not a non-match.

Do not introduce a security platform or sandbox as speculative DFX in the Demo. Equally, do not describe the trusted-code model as safe for untrusted code.

## 9. Versioning and compatibility

- Use a 0.x version while the public API is experimental.
- Breaking changes are allowed during prototyping but must be called out in the PR and release notes.
- Do not claim a stable public API or production readiness.
- The Python convention is separate from the existing CA-SL 1.6.0 YAML semantics. Do not silently modify, migrate, or claim compatibility with CA-SL 1.6.0.
- Any future integration into `ca-agent-next` is a separately tracked step after the prototype has evidence of a coherent design and working vertical slice.

## 10. Definition of done

A change is done only when its acceptance criteria are met, tests are run, actual results are recorded, and known limitations are stated. Documentation-only decisions may be accepted as design baselines, but they must not be described as implemented Runtime behavior.
