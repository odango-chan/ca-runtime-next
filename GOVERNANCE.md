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

An ADR should be short: context, decision, consequences, and alternatives considered. Do not create an ADR for routine implementation details. An ADR in an unmerged PR remains `Proposed`; mark it `Accepted` only after the decision is merged or separately ratified with an explicit governance record. A Draft PR must not present its ADR as an accepted repository baseline.

## 4. Pull Request acceptance

Every substantive PR must state:

1. **Scope:** what changes and what is deliberately not changed.
2. **Acceptance criteria:** observable conditions for completion.
3. **Implementation status:** Not implemented, Partial, or Verified for relevant items.
4. **Tests and evidence:** exact commands and actual results; include reproducible evidence for semantic behavior.
5. **Known limitations:** unresolved cases, unsupported paths, and any assumptions.

Reviewers must be able to trace changed behavior to tests or other concrete evidence. A green CI result does not prove semantics that the tests do not exercise. Deterministic tests for an executable Skill belong in that Skill's `tests/`; Runtime implementation tests belong in the Runtime repository's top-level `tests/`. Use ordinary pytest tests, fixtures and parametrization; do not introduce a custom Case DSL. An optional `case_id` marker may preserve a Case identifier. Optional Skill `evals/` content is for LLM/behavioral evaluation, not a substitute for deterministic tests.

## 5. Implementation integrity — hard requirements

The following are not acceptable:

- empty functions, placeholder returns, or hard-coded mock results presented as working behavior;
- a Demo that only prints expected output while bypassing the real execution path;
- silently converting `UNKNOWN` to `PASS`, `FAIL`, or ordinary `FAILED`;
- allowing Procedure code to perform any external side effect outside a declared Capability and the Host boundary;
- retrying a Mutation with `OUTCOME_UNKNOWN` before Receipt-based reconciliation;
- reporting business success without the Runtime's goal Postcondition PASS gate;
- treating Observation as synonymous with a Boolean check or Postcondition;
- accepting self-authored Evidence as independently verified Evidence;
- claiming a Provider, protocol adapter, CLI command, or end-to-end flow is implemented without a runnable test or reproducible evidence.

An in-memory Owner/Provider may be used only in tests, including a test of the end-to-end Runtime path. Such evidence covers the Runtime path and fixture behavior only. Real Provider integration requires its own evidence.

Keep evidence scope explicit: a Mock Owner test exercises the Runtime against a fixture and does not prove real Owner integration; a real Owner/Provider integration test proves only that integration; an end-to-end test proves only the ingress-to-response path actually exercised. A pytest PASS is a test-runner result, not a CA Run Outcome and not an evidence-tier upgrade. Tests that claim business success must assert the Runtime's actual Outcome and required Postcondition evidence. Runtime must not load or scan Skill `tests/` or `evals/`; pytest remains a development/test dependency, not a Runtime dependency. Skill source packages retain these development assets, while a production Runtime bundle may omit them.

## 6. Semantic invariants

The following CA semantics are mandatory even in the smallest Demo:

- Keep **Precondition**, **Operation**, **Observation**, and **Postcondition** distinct.
- `@check` is a lightweight core authoring marker. `ctx.precondition()` and `ctx.postcondition()` accept only `@check` callables; unmarked callables or `@node`/`@procedure` callables used as Checks fail the Run as `INVALID_CHECK_CALLABLE` (`FAILED`, exit 1). Combining core decorators on one callable fails binding as `BINDING_ERROR`. Direct Python calls to a `@check` function do not record a Runtime Verdict. When evaluated by a stage API, a Check exception becomes `UNKNOWN`/`UNRESOLVED` (exit 3), while `bool`, `None`, or another non-`Verdict` return becomes `INVALID_CHECK_RESULT`/`FAILED` (exit 1). Explicit `FAIL` is `FAILED`; explicit `UNKNOWN` is `UNRESOLVED`; `PASS` continues. Execution Outcomes remain separate. Check functions may be colocated in `procedure.py` or imported from an optional helper module; `checks.py` is not mandatory.
- Preserve uncertainty. Unknown facts or uncertain execution results do not become success by default.
- Evidence retains provenance and is verified at the appropriate Host/Owner boundary.
- Mutating Operations must produce or reference a Receipt.
- Host enforces authorization and the Receipt-based Mutation guard. Each Mutation Capability's Owner contract declares `mutation_key_fields`; Host applies schema defaults, rejects undeclared fields, and canonicalizes the selected projection with RFC 8785 JCS within the Host-session/Owner/Capability scope. Duplicate `PENDING` or `OUTCOME_UNKNOWN` effects remain `UNRESOLVED`; duplicate `COMMITTED` effects fail without dispatch. Only verified `NOT_COMMITTED` following reconciliation permits an explicitly requested and re-authorized retry through `retry_of_receipt_ref`; the retry creates a new Receipt linked to the original. No automatic retry is allowed.
- Run success requires at least one goal Postcondition aggregate of `PASS` for the latest successful Host-verified Observation epoch after the final Operation. A later successful Observation invalidates all earlier goal PASS results; checks must be re-evaluated against the latest Observation before success. Calling `ctx.succeed()` with stale goal evidence fails as `STALE_GOAL_CHECK` (exit 1).
- Capability identity and its Callable contract are owned by the canonical Owner/Provider package; a Skill declares a dependency rather than inventing a duplicate identity.
- Skill ID is the `name` field in `SKILL.md` frontmatter; it must be present and unique among installed Skills, and must not be derived from a filesystem path.
- The CLI target contract is shared by `ca dispatch` and `ca run`: both emit the documented JSON result and use exit codes 0/1/2/3. `dispatch` evaluates `when.py`; direct `run` skips Resolver selection and does not load `when.py`.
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

Keep the initial implementation to local execution, a small CLI, basic structured execution records, focused tests, and a real vertical example. Use pytest directly for the first Demo; do not build a custom Case runner, test DSL, evaluation platform or test-discovery subsystem. Keep Skill tests with their Skill and Runtime tests at the Runtime repository root.

## 8. Trust boundary

Trusted Skill entry modules and their imports must be side-effect-free at load time. At execution, Skill code and local helpers may use only pure computation on explicit inputs and the documented Runtime API. Direct filesystem reads or writes, network, subprocesses, ambient clock and randomness, and mutable global state are outside the authoring contract. Route required external facts and effects through an authorized Host Capability. Review and focused tests check this convention. Python code runs with process privileges, without a sandbox or a static proof of conformance, determinism, or path coverage.

Resolver loads only independent selection modules and evaluates only the validated SelectionEvent. Selection exceptions abort selection.

## 9. Versioning and compatibility

- Use a 0.x version while the public API is experimental.
- Breaking changes are allowed during prototyping but must be called out in the PR and release notes.
- Do not claim a stable public API or production readiness.
- The Python convention is separate from the existing CA-SL 1.6.0 YAML semantics. Dynamic Python paths do not carry the static DAG guarantees of CA-SL 1.6.0.
- Any future integration into `ca-agent-next` is a separately tracked step after the prototype has evidence of a coherent design and working vertical slice.

## 10. Definition of done

A change is done only when its acceptance criteria are met, tests are run, actual results are recorded, and known limitations are stated. Documentation-only decisions may be accepted as design baselines, but they must not be described as implemented Runtime behavior.
