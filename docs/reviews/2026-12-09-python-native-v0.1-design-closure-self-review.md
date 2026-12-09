# Self-review: third design revision of Python-native Runtime v0.1

- **Document type:** Author self-assessment, not an independent review, not an APPROVE and not a design freeze
- **Repository:** odango-chan/ca-runtime-next
- **Subject:** PR #16 third design revision (`docs/design/python-native-skill-authoring-v0.1.md`, `docs/adr/0004-python-native-skill-authoring-v0.1.md`, `docs/architecture.md`, this record)
- **Revision base reviewed and superseded:** `ae34ab32db42650977f77fa2b0b60bada29b26aa`
- **Reviews being answered:** implementation-feasibility review `6257809651`, cross-artifact integration review `6257833237`, the two independent reviews of head `2793c18c` (`6258835189`, `6258835535`), and the two independent reviews of head `bf58a2f` (`6259264803`, `6259265222`), whose P1/P2 findings are fixed at the current head
- **Architecture correction applied:** Python-native Runtime v0.1 is an independent new Runtime; backward compatibility with the YAML Runtime is not a v0.1 requirement.
- **Target base:** `main @ c006e773e8105eb608685bee65b8e94b13cc0992`
- **Date:** 2026-12-09

## 1. Purpose and method

The two independent reviews at `ae34ab3` found P1-07 through P1-10 plus P2 clarifications. The project owner then fixed the architecture principle: the Python-native Runtime is a new, independent Runtime and no legacy compatibility surface is required. This revision answers both the findings and the principle.

The self-review asks one question:

> Given only the revised design document, ADR 0004, the existing `main` Runtime source and tests (read-only), the pinned Owner/Provider artifacts and the PR #15 prototype as read-only evidence, can an implementer build Phase A without inventing a key control semantic, result state, Schema rule, kernel interface, verifier rule or acceptance criterion?

Method:

1. Read the complete PR #16 diff, both review bodies, Issue #13, `main @ c006e773` (`model.py`, `runtime.py`, all tests), ADR 0001/0002, PR #15's authoring surface and fixture, and the pinned Owner 1.6.0 / Provider v3 artifacts.
2. Apply the independence decision: remove every requirement that existed only to coexist with the YAML Runtime; confirm the existing Runtime is not modified.
3. Walk each active finding (P1-01..P1-10, P2-01..P2-15) against the revised sections and record the concrete decision, section and acceptance test.
4. Walk the withdrawn-requirement table (§17.1.2) and confirm no withdrawn notion survives elsewhere as a requirement.
5. Cross-check every type name, signature, field and count used in more than one section, including the new `LoweredCapture`/`LoweredPredicateSite`/`RegisteredCapture`/`RegisteredPredicateSite` chain and the `output_snapshot`/`output_digest` consumers.
6. Re-check the MAS Create happy path: 16 Nodes, 15 calls (13 MUTATION + 2 READ), 13 COMMITTED current records, 15 raw EvidenceRefs, 2 VerifiedEvidence, actions 15 / budget 16, one Goal PASS, plus the new NAS PDU Session Type negative case.
7. Check the four files for consistent phase-gate and independence language and for any surviving legacy adapter, `CallResult`, Observation/Evidence-Map mode, multi-minor matrix or shared-kernel extraction statement.

## 2. What changed in this revision

| Finding | Revision |
|---|---|
| P1-07 | Section 4.4 adds dense `captures` and `predicate_sites` tables (`LoweredCapture`, `LoweredPredicateSite`) to `LoweredSkillModule`, `capture_ids`/`predicate_site_ids`/`allowed_attr_names` to `NodeCode`, and `RegisteredCapture`/`RegisteredPredicateSite` to `RegisteredSkill`. Section 4.4 fixes exact id-to-binding resolution and digest participation; Section 9.3/9.5 fix runtime resolution by table index. |
| P1-08 | Section 4.6 Step 4 defines `ModuleImageVerifier` (module container shape only, never executed, owns the nested-`CodeType` count) and `NodeCodeVerifier` (each callable, CPython 3.11 opcode/operand/jump allowlist, zero nested `CodeType`s, calls only to the lowered private `ctx` methods). Transfer/terminal forms lower to `ctx._next`/`ctx._terminal` instead of global token classes, so the verifier accepts the mandated lowering. Section 7.11 pins exactly CPython 3.11 with an `INTERPRETER_MISMATCH` gate before parsing and re-checked per stage; no 3.12/3.13 matrix. |
| P1-09 | Section 3.4 makes `phase` and `bindings_schema` mandatory and fixes `PredicateEvaluator = Callable[[Mapping[str, object]], Verdict]`. Section 9.3/9.5 have one evaluator invocation. Section 11.1 fixes result/exception semantics. Legacy check adapter, Observation positional mode, Evidence-Map keyword mode and nullable legacy variants are removed. |
| P1-10 | Section 8.2 adds `CallRecord.output_snapshot` and `output_digest` created once in `dispatch()`; `UseResult.output`, business fields, cross-Node `_read_output` and Predicate Evidence all read it through `kernel.call_record`. Section 9.3 defines the accessor; Section 8.3/6.2 state the single-store rule. Legacy `CallResult` translation removed. |
| P1-04 rewrite | Section 9 is rewritten as "one native kernel, no adapters": `ca_runtime_native` layout, kernel state/operations/ownership/transitions/conformance, no `CallPlan`, no `failure_routes`, no legacy adapter, no shared-kernel extraction. |
| P2-04 | Section 8.8 restates the dedupe revision rule as the native Runtime's own semantics; no "preserve legacy" framing. |
| P2-05 | Section 7.11 pins CPython 3.11 only; deletes the 3.12/3.13 support matrix. |
| P2-09 | Removed as a design requirement. PR #15 is a separate prototype, is not a v0.1 dependency and does not gate Phase A. |
| P2-10 | Section 7.8 gains the schema-valued `additionalProperties` rule; Section 14.6 items 4a/18a require accepted and rejected tests. |
| P2-11 | `docs/architecture.md` §3 now states `HostResult.evidence` carries raw `EvidenceRef` descriptors and verification produces `VerifiedEvidence`. |
| P2-12 | Section 13.8 fixes the TS 24.501 PDU Session Type mapping (`1 = IPv4`) as a declared fixture Predicate invariant; Section 13.9 row 21 adds the exact negative test. |
| P2-13 | Section 4.6 Step 2 fixes one module-docstring rule: accepted at validation, stripped at lowering; Section 12.1/12.2 and Section 14.2 item 12 align. |
| P2-14 | Section 11.1 removes routes and states that invalid results/bindings block `FAILED` with no route path. |
| P2-15 | Section 7.11 + Section 4.6 version pin: CPython 3.11 only; another minor is `INTERPRETER_MISMATCH`. |

## 3. Independence decision checks

- The design no longer requires a legacy adapter, a `CallResult` bridge, a shared kernel, Observation positional mode, Evidence-Map keyword mode, `failure_routes`, `on_fail`/`on_unknown`, a `RunResult.checks` compatibility view or a multi-minor interpreter matrix.
- The new Runtime lives in `ca_runtime_native`, defines its own model and `HostPort`, and imports nothing from `ca_runtime`.
- The existing YAML Runtime (`run_procedure`, `SkillContract`, `Check`, `CallResult`, tests) is not modified, not a dependency and not a native acceptance gate.
- No YAML Skill, YAML artifact, Compiler artifact or earlier `procedure.py` contract is consumed, migrated, translated or compatibility-tested.
- No reserved interface, nullable field, hook or abstract base class exists for hypothetical future compatibility.
- §17.1.2 records every removed requirement with its former location and the reason, so a later reader cannot silently reintroduce it.

## 4. Can an implementer answer the critical questions without inventing semantics?

| # | Implementer question | Answer supplied | Residual judgement |
|---:|---|---|---|
| 1 | How does a validated Node become a callable? | Section 4.6 Steps 1-9: rewrite, docstring strip, compile, extract, two verifiers, `FunctionType`, globals table, freeze. | Low. |
| 2 | How does lowered code resolve a capture or Predicate site? | Section 4.4: dense tables, exact id indexing, registration resolution by `(capability_id, callable_id)` / `predicate_id`+phase+digest, digest participation. | Low. |
| 3 | How is a modified AST or tampered image detected? | Deep copies, `tree_digest`, revalidation, `AST_DIGEST_MISMATCH`, `ModuleImageVerifier`/`NodeCodeVerifier`, `exec_image_digest`, `MODULE_IMAGE_INVALID`/`NODE_IMAGE_INVALID`. | Low. |
| 4 | Which Python version, and how are opcodes handled? | Exactly CPython 3.11; verifier table pinned; first tag check before parsing and re-checked per stage; transfers lower to `ctx` methods so every `CALL` target is a lowered `ctx` method. | Low. |
| 5 | How are nested inline Schemas represented? | `SchemaLocation(root, pointer)` + `ResolvedSchema`/`FieldLookup`; no synthetic `SchemaRef`. | Low-medium: JSON Pointer rules explicit; union ambiguity is fail-closed. |
| 6 | How is a canonical Predicate alias bound and invoked? | `PredicateBinding` + frozen `SkillBindings`; mandatory phase and bindings schema; one Mapping invocation; registry snapshot digest. | Low. |
| 7 | What exactly does a deduplicated call expose? | Section 8.6 and 8.11: `NOT_DISPATCHED`, `commit_state=None`, only `prior_*`. | Low. |
| 8 | Where is call output stored and how is it shared? | Section 8.2: one immutable `output_snapshot` + `output_digest`; all consumers resolve through `kernel.call_record`; no second store. | Low. |
| 9 | How many Evidence records exist? | 15 raw + 2 verified, asserted separately; raw descriptors are never called verified. | Low. |
| 10 | What is the Predicate error contract? | Section 11.1: PASS/FAIL/UNKNOWN, `CHECK_EXCEPTION → UNRESOLVED`, `INVALID_CHECK_RESULT → FAILED`; no routes. | Low. |
| 11 | Which Schema implementation and refinement rules? | 2020-12, `jsonschema`/`referencing`, registry-only refs, `format` annotation-only, per-keyword refinement including schema-valued `additionalProperties`. | Low-medium: algorithm choice remains, accept/reject behavior is pinned. |
| 12 | When may Phase A start? | Section 2.3 and 15.1: after design closure, ADR acceptance and maintainer authorization; no #197 dependency; existing Runtime untouched. | Low. |

## 5. Explicit evidence-honesty correction (P2-07)

The earlier revision reported "204 ad-hoc assertions, 0 failures". That number is **not** evidence for this design in any of the following senses:

- it was not produced by CI;
- it was not an independent review;
- it did not exercise the proposed parser, lowerer, kernel, Schema resolver, Predicate engine or Fake Host;
- it was a temporary local script that is not committed and cannot be reproduced from this PR;
- it does not prove any real Owner/Provider integration.

The claim remains withdrawn from the acceptance narrative. The durable reproduction mechanism is the committed `tests/fixtures/mas_create/fixture.lock.json` required by Section 13.10, together with the test suite in Section 14. Until that lock and suite exist, this PR claims no design pass beyond document consistency.

## 6. Cross-document consistency checks performed

- Section numbers and cross-references resolve after the edits (0-18; 17.1 matrix, 17.1.2 withdrawn table, 17.5 ownership table).
- `UseResult`/`CallRecord`/`output_snapshot` field lists agree between Section 3.2, Section 8.2 and Section 9.3.
- `LoweredSkillModule` tables agree between Section 4.4, Section 4.6 Step 5, Section 9.3 and Section 17.3.
- `NodeSkillContract`, `SkillBindings`, `PredicateBinding`, `PredicateContract` and `CapabilityBinding` signatures agree across Sections 3.3, 3.4, 3.5 and 7.4.
- The single-Mapping evaluator contract agrees across Sections 3.4, 9.3, 9.5 and 11.1; no positional/evidence-map path remains.
- The two Evidence counts (15 raw, 2 verified) agree across Sections 8.5, 13.6, 13.7, 14.8, 14.12 and 17.1.
- The dedupe revision rule agrees across Sections 8.8, 9.2, 9.6, 13.9 and 14.11.
- CPython 3.11 pin agrees across Sections 4.6, 7.11, 14.2 and 17.1.
- Module-docstring rule agrees across Sections 4.6 Step 2, 12.1, 12.2 and 14.2 item 12.
- NAS PDU Session Type mapping agrees across Sections 13.8, 13.9 row 21 and 14.12 item 13.
- Phase A/Phase B and independence language agree across Section 2, Section 15, ADR 0004 and `docs/architecture.md`.
- The authoring import is `ca_runtime_native` everywhere; no accepted source imports `ca_runtime`.
- The native model types and `HostPort` protocol are defined in design Section 9.1.1 and referenced from the index.
- All four changed Markdown files are valid UTF-8 without BOM and without replacement characters (checked mechanically).
- Review-round corrections: the Node verifier accepts the mandated `ctx._next`/`ctx._terminal` lowering with zero nested `CodeType`s and `UNARY_POSITIVE`; the Predicate Evidence path has an explicit two-stage validation with typing-only `binding_type`; `docs/architecture.md` was restored from its clean parent blob and re-edited in UTF-8.
- No section still requires ca-agent-next #197 for Phase A.
- No section requires a legacy adapter, shared kernel or compatibility surface.
- PR #16 remains OPEN / Draft; ADR 0004 remains Proposed; no merge, Ready, release, Tag, APPROVE or design freeze is claimed.
- PR #15, ca-skills #105, ca-agent-next, CA-SL 1.6.0, Compiler `/2`, Owner MAS 1.6.0 and the current YAML E2E are untouched.

## 7. Residual risks and open items

1. **No implementation exists.** The native package, kernel, Schema resolver, Predicate registry, verifiers and Fake Host are design targets.
2. **No Fake Host acceptance pass is claimed.** The fixture-local files, N1 artifact and lock do not exist yet.
3. **Independent review is still required.** This record cannot substitute for it.
4. **Verifier maintenance risk.** The two verifiers are pinned to CPython 3.11 bytecode. A future interpreter minor requires a new design revision and verifier table; this is a deliberate v0.1 limitation, not an implementation choice.
5. **Dominance and refinement algorithm choice.** Behavior is pinned by the accept/reject tests; the algorithms themselves are implementation choices.
6. **JSON Schema dependency adoption.** The implementation PR must add and lock `jsonschema`, `referencing` and `rfc8785`; this design PR intentionally does not change `pyproject.toml`.
7. **Phase B remains unauthorized.** No real E2E, YAML, Owner/Provider or 5GC evidence is implied.
8. **PR #15 disposition.** Out of scope for this design and not a Phase A gate; the maintainer may handle it separately.

## 8. Review-round corrections applied before re-review

Review-round → findings → closure mapping for this PR:

| Round | Head reviewed | Review ids | Findings closed at this head |
|---|---|---|---|
| 1 | `4ed4e459` | `6256809027`, `6256831183` | six P1 and nine P2 design findings, closed by the second revision (`ae34ab3`) |
| 2 | `ae34ab32` | `6257809651`, `6257833237` | P1-07..P1-10 and P2 clarifications, closed by the third revision (`2793c18c`) |
| 3 | `2793c18c` | `6258835189`, `6258835535` | dropped capture/site metadata, verifier scope, evaluator contract, output storage, schema-valued `additionalProperties`, Evidence wording, NAS mapping, docstring rule, invalid-result semantics |
| 4 | `bf58a2f` | `6259264803`, `6259265222` | success-terminal protocol, `sys.modules` assertion, digest retention, field parity, `RUN_BLOCKED`, `.pyi` typing, N1 alias, review attribution |
| 5 | `d0fa86a` | closing delta review `6259644489` | pipeline-scoped `sys.modules` assertion, digest encoding, `RUN_BLOCKED` carve-out/test, attribution, §10.1 wording |
| 6 | `e7b0899` | final delta re-review `6259818347` | **READY**; two non-blocking P2 wording corrections applied at the current head |

After the independent review rounds on heads `2793c18c` and `bf58a2f`, the following corrections were made and are covered by the current document:

- transfer/terminal lowering targets private `ctx` methods (`_next`/`_terminal`), the Node verifier owns zero nested `CodeType`s and allows `UNARY_POSITIVE`, and the exact call pattern is normative;
- `ctx.succeed()` always returns a success terminal token, and `finish` maps it through blocker priority and the Goal gate, so a gate failure is `INCOMPLETE_GOAL_CHECKS`/`STALE_GOAL_CHECK`, never `NODE_RETURNED_WITHOUT_TRANSFER`;
- the `sys.modules` test no longer claims the Runtime-under-test package is absent;
- `RegisteredSkill` retains `module_code`, `node_codes`, `lowered_tree_digest` and `slot_table`, so the image/namespace digests are re-derivable;
- the two-stage Predicate Evidence validation is explicit (whole `output_snapshot` against `value_schema`; `binding_type` typing-only and never constraining evaluator input), and the Goal-context projection no longer makes the RELEASED/UNKNOWN scenarios invalid bindings;
- `UseResult` field parity/audit-only fields are stated; `RUN_BLOCKED` is in the predicate mapping and the author-facing return is always a `Verdict`;
- native-model references (`invocation.request["pduSessionId"]`), the N1 slot alias in the fixture lock, the P2-05 `requires-python` wording, the `.pyi` create-context typing, the Issue #13 attribution and the review-round attribution are corrected.

## 9. Author verdict

By this author self-assessment, the third revision is **implementable as an independent Runtime without inventing the key control, binding, output, kernel, verifier or phase-gate semantics**, provided the implementer also has the pinned Owner/Provider artifacts and follows the test plan. It is not a claim that the design is accepted, that ADR 0004 is approved, that the implementation or Fake Host passes, or that PR #16 is ready to merge or leave Draft. The next required step is an independent implementation-feasibility review, then an independent cross-artifact integration review, on the exact revised head, followed by the maintainer's decision.
