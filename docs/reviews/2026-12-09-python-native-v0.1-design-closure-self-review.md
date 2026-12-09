# Self-review: second design revision of Python-native Skill authoring v0.1

- **Document type:** Author self-assessment, not an independent review, not an APPROVE and not a design freeze
- **Repository:** odango-chan/ca-runtime-next
- **Subject:** PR #16 second design revision (`docs/design/python-native-skill-authoring-v0.1.md`, `docs/adr/0004-python-native-skill-authoring-v0.1.md`, `docs/architecture.md`, this record)
- **Revision base reviewed and superseded:** `4ed4e459c46b0d5ed8dc8d4724f1887f4c97c23c`
- **Reviews being answered:** implementation-feasibility review `6256809027` and cross-artifact integration review `6256831183`
- **Target base:** `main @ c006e773e8105eb608685bee65b8e94b13cc0992`
- **Date:** 2026-12-09

## 1. Purpose and method

The two independent reviews at `4ed4e45` found six P1 design gaps and nine P2 clarifications. This revision answers them in the four documentation files without starting implementation.

The self-review asks one question:

> Given only the revised design document, ADR 0004, the existing `main` Runtime source and tests, the PR #15 prototype as read-only evidence, and the pinned Owner/Provider artifacts, can an implementer build Phase A without inventing a key control semantic, result state, Schema rule, kernel interface or acceptance criterion?

Method:

1. Read the complete PR #16 diff, both review bodies, Issue #13, `main @ c006e773` (`model.py`, `runtime.py`, all tests), ADR 0001/0002, PR #15's authoring surface and fixture, and the pinned Owner 1.6.0 / Provider v3 artifacts.
2. Walk each P1 finding against the revised sections and record the concrete decision, section and acceptance test.
3. Walk each P2 finding and confirm the contract is either pinned or explicitly marked out of scope.
4. Cross-check every type name, signature, field and count used in more than one section.
5. Re-check the MAS Create happy path: 16 Nodes, 15 calls (13 MUTATION + 2 READ), 13 COMMITTED current records, 15 raw EvidenceRefs, 2 VerifiedEvidence, actions 15 / budget 16, one Goal PASS.
6. Check the four files for consistent phase-gate language and for any surviving wait-for-#197 statement.

## 2. What changed in this revision

| Finding | Revision |
|---|---|
| P1-01 | Section 4.4 defines `LoweredSkillModule`, `NodeCode`, `CodeSlot`; Section 4.6 defines the nine-step lowering/compile/extract/verify/`FunctionType`/namespace mechanism; Section 4.3 adds AST deep copies, `tree_digest`, revalidation and construction guards; Section 4.6 step 8 proves why module/decorator/import side effects cannot occur. |
| P1-02 | Section 3.4 adds `PredicateBinding`/`EvaluatorIdentity`; Section 3.5 defines frozen `SkillBindings`, alias identity, duplicate/override rules and digest participation; Section 7.3 replaces `field_schema -> SchemaRef` with `SchemaLocation`/`ResolvedSchema`/`FieldLookup`; Section 6.7 fixes nested `.pyi` typing. |
| P1-03 | Section 3.2 and Section 8.2 split current-attempt fields from `prior_*`; Section 8.6 is rewritten with separate current/prior columns; Section 8.11 answers the six required questions; Section 8.10 rewrites the invariants; Section 13.9 row 8 follows the split. |
| P1-04 | Section 9.3 adds `CallPlan`, `EvidenceBinding`, `PredicateEvaluation.on_fail/on_unknown`; Section 9.5 is a normative legacy mapping table covering Capabilities, Checks, Goal checks, `failure_routes`, `on_fail`/`on_unknown`, both postcondition modes and Node tracing; Section 9.4/9.6/9.7 are extended; Section 14.11 adds route-parity, postcondition-mode and dedupe-revision tests. |
| P1-05 | Section 8.5 defines the two evidence populations (15 raw, 2 verified) and the no-reuse rules; Section 13.6/13.7 and 14.8/14.12 assert them separately. |
| P1-06 | Section 2.3 replaces the #197 gate with Phase A/Phase B; Section 15.1/15.2 and ADR 0004 and architecture.md are aligned; Issue #13 is revised. |
| P2-01 | Section 7.9 pins JSON Schema 2020-12, `jsonschema>=4.23,<5`, `referencing`, registry-only `$ref`, `format` annotation-only, `rfc8785`. |
| P2-02 | Section 7.8 adds the per-keyword refinement relation and the `PROVEN`/`REJECTED`/`UNPROVABLE` rule. |
| P2-03 | Section 7.10 and Section 3.4 add `EvaluatorIdentity` into the registry snapshot digest. |
| P2-04 | Section 8.8 chooses decision A (legacy behavior) and Section 9.6/9.7 pin it; the contradictory row is withdrawn. |
| P2-05 | Section 7.11 pins supported minors, grammar version, `interpreter_tag` and no-cache/no-reuse. |
| P2-06 | Sections 4.1/4.3/4.4/3.5/9.3 define the missing types; Section 17.5 records ownership/lifetime/visibility. |
| P2-07 | The 204-assertion claim is removed as evidence; this record states explicitly that the check was author-side ad-hoc work, not CI, not independent and not runtime evidence. |
| P2-08 | Sections 7.4, 13.10, 13.11 define the Host-private artifact key, slot, committed bytes and no-leak test. |
| P2-09 | Section 2.1 keeps PR #15 OPEN / Draft, non-normative, not a merge target and untouched. |

## 3. Can an implementer answer the critical questions without inventing semantics?

| # | Implementer question | Answer supplied | Residual judgement |
|---:|---|---|---|
| 1 | How does a validated Node become a callable? | Section 4.6 steps 1-9: rewrite, compile, extract, verify, `FunctionType`, globals table, freeze. | Low. |
| 2 | When are C/P/Predicate bindings injected? | Validation resolves aliases; lowering folds C and emits predicate slots; registration binds canonical objects by identity. | Low. |
| 3 | How is a modified AST detected? | Deep copies at boundaries, `tree_digest`, revalidation before rewrite, `AST_DIGEST_MISMATCH`, image digest at registration. | Low. |
| 4 | How are nested inline Schemas represented? | `SchemaLocation(root, pointer)` + `ResolvedSchema`/`FieldLookup`; no synthetic `SchemaRef`. | Low-medium: JSON Pointer rules are explicit; union ambiguity is fail-closed. |
| 5 | How is a canonical Predicate alias bound? | `PredicateBinding` + frozen `SkillBindings`; `contract_digest` and registry snapshot digest. | Low. |
| 6 | What exactly does a deduplicated call expose? | Section 8.6 row 16/17 and Section 8.11: `NOT_DISPATCHED`, `commit_state=None`, only `prior_*`. | Low. |
| 7 | How does the legacy adapter reach the kernel without a second state machine? | Section 9.5 mapping table plus `CallPlan`/`EvidenceBinding`; kernel owns routes and trace. | Low-medium: the adapter must be written carefully, but the mapping is complete. |
| 8 | How many Evidence records exist? | 15 raw + 2 verified, asserted separately. | Low. |
| 9 | Which Python version and cache identity? | 3.11 gate, 3.12/3.13 supported, `interpreter_tag` in digests, no serialization. | Low. |
| 10 | Which JSON Schema implementation and dialect? | 2020-12, `jsonschema`/`referencing`, registry-only refs, `format` annotation-only. | Low. |
| 11 | When may Phase A start? | Section 2.3 and 15.1: after design closure, ADR acceptance and maintainer authorization; no #197 dependency. | Low. |

## 4. Explicit evidence-honesty correction (P2-07)

The previous revision reported "204 ad-hoc assertions, 0 failures". That number is **not** evidence for this design in any of the following senses:

- it was not produced by CI;
- it was not an independent review;
- it did not exercise the proposed parser, lowerer, kernel, Schema resolver, Predicate engine or Fake Host;
- it was a temporary local script that is not committed and cannot be reproduced from this PR;
- it does not prove any real Owner/Provider integration.

The claim is therefore withdrawn from the acceptance narrative. The durable reproduction mechanism is the committed `tests/fixtures/mas_create/fixture.lock.json` required by Section 13.10, together with the test suite in Section 14. Until that lock and suite exist, this PR claims no design pass beyond document consistency.

## 5. Cross-document consistency checks performed

- Section numbers and cross-references resolve after the edits (0-18, 17.1 matrix, 17.5 ownership table).
- `UseResult`/`CallRecord` field lists agree between Section 3.2 and Section 8.2.
- `NodeSkillContract`, `SkillBindings`, `PredicateBinding` and `CapabilityBinding` signatures agree across Sections 3.3, 3.4, 3.5 and 7.4.
- `LoweredSkillModule`/`RegisteredSkill` fields agree between Section 4.4 and Section 9.3.
- The two Evidence counts (15 raw, 2 verified) agree across Sections 8.5, 13.6, 13.7, 14.8, 14.12 and 17.1.
- The dedupe revision rule agrees across Sections 8.8, 9.6, 9.7, 13.9 and 17.1.
- Phase A/Phase B language agrees across Section 2.3, Section 15, ADR 0004 and `docs/architecture.md`.
- No section still requires ca-agent-next #197 for Phase A.
- PR #16 remains OPEN / Draft; ADR 0004 remains Proposed; no merge, Ready, release, Tag, APPROVE or design freeze is claimed.
- PR #15, ca-skills #105, ca-agent-next, CA-SL 1.6.0, Compiler `/2`, Owner MAS 1.6.0 and the current YAML E2E are untouched.

## 6. Residual risks and open items

1. **No implementation exists.** The design is a target; the code objects, kernel, Schema resolver, Predicate registry and Fake Host are not written.
2. **No Fake Host acceptance pass is claimed.** The fixture-local files, N1 artifact and lock do not exist yet.
3. **Independent review is still required.** This record cannot substitute for it.
4. **Dominance and refinement algorithm choice.** Behavior is pinned by the accept/reject tests; the algorithms themselves are implementation choices.
5. **Legacy extraction risk.** The extraction touches the only implemented state machine. The mitigation is the unchanged legacy suite plus kernel/conformance tests, and the call-id correction is explicitly scoped.
6. **JSON Schema dependency adoption.** The implementation PR must add and lock `jsonschema`, `referencing` and `rfc8785`; this design PR intentionally does not change `pyproject.toml`.
7. **Phase B remains unauthorized.** No real E2E, YAML, Owner/Provider or 5GC evidence is implied.
8. **PR #15 disposition.** Still a maintainer decision after ADR 0004 acceptance; this revision does not touch it.

## 7. Author verdict

By this author self-assessment, the second revision is **implementable without inventing the key control, binding, state, kernel or phase-gate semantics**, provided the implementer also has the pinned Owner/Provider artifacts and follows the test plan. It is not a claim that the design is accepted, that ADR 0004 is approved, that the implementation or Fake Host passes, or that PR #16 is ready to merge or leave Draft. The next required step is an independent implementation-feasibility review, then an independent cross-artifact integration review, on the exact revised head, followed by the maintainer's decision.
