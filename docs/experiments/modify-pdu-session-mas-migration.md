# MAS Modify PDU Session — Python syntax migration

- **Status:** syntax experiment / not executable / not production-qualified
- **Runtime design base:** ca-runtime-next main at 623d52f3ac84133fdd4e3e53bb55efb9b2fb7c70
- **Source repository:** odango-chan/ca-skills
- **Pinned source commit:** 521bc6c2e074d5a6d0cef3a749b71145a6d674d7
- **E2E evidence:** ca-agent-demo/artifacts/reviews/20261123-scheme-c-e2e/

This experiment migrates only the real MAS Modify Skill. It does not modify
ca-skills, implement Runtime, or migrate Create / Release.

## 1. Source provenance and evidence boundary

The 2026-11-23 Scheme C E2E report identifies the exercised Skill source as
ca-skills PR #84, branch feat/scheme-c-merged-owner-procedures, at 521bc6c.
The pinned source files are:

| Source file | Blob SHA |
|---|---|
| examples/skills/modify-pdu-session-mas/SKILL.md | 608a423b4fb4f5e9108782e39657ee0a0c0555a3 |
| assurance/contract.yaml | 9095ca7a9240c256f512b356df2ccdf4013a3e05 |
| assurance/procedure.yaml | 5de7acf9ef1a75d9c6b7b2a370b658523d3a99b6 |
| assurance/predicates.yaml | 96b4dba556a809844007be065b3f12975a81fb48 |
| references/openamsm-operation-mapping.md | 79ac872a1aa0ef719a6235455ac6f1cc4ae570d1 |
| schemas/modify-request.schema.yaml | edbe6ec6dd72044832625c46f12008f4f46b73d9 |

The E2E report says the Skill was executed through an explicit Development
Closure. This is consistent with the source's NOT_QUALIFIED / NOT_LINKABLE
label: the source could be built and exercised for development, but was not
production-linkable. The E2E report marks CA_AGENT_MODIFY_E2E_PASS as
Development and PRODUCTION_QUALIFICATION_PASS as BLOCKED. Mutation evidence
records COMMITTED_NO_RECEIPT / commit_proof=ABSENT; this is not production
Receipt/Reconcile proof.

Evidence references:

- [Scheme C E2E report](https://github.com/odango-chan/ca-agent-demo/blob/main/artifacts/reviews/20261123-scheme-c-e2e/README.md)
- [Run manifest](https://github.com/odango-chan/ca-agent-demo/blob/main/artifacts/reviews/20261123-scheme-c-e2e/run-manifest.json)
- [Modify MAS evidence](https://github.com/odango-chan/ca-agent-demo/blob/main/artifacts/reviews/20261123-scheme-c-e2e/modify-mas-evidence.json)
- [Pinned source Skill](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/modify-pdu-session-mas/SKILL.md)
- [Pinned source Procedure](https://github.com/odango-chan/ca-skills/blob/521bc6c2e074d5a6d0cef3a749b71145a6d674d7/examples/skills/modify-pdu-session-mas/assurance/procedure.yaml)

**Evidence consistency note:** the E2E README records Modify Run ID
run:mas:mod:5d836392251b7859bfcb, while the run manifest and
modify-mas-evidence.json record run:mas:mod:211672a0ee34a9785eb1. This
experiment does not silently choose one identifier; the evidence record should
be reconciled separately.

The evidence agrees on the meaningful target: QFI 1, 5QI 1, GBR UL/DL
100000, MBR UL/DL 200000; the Mutation output reports qos_delta_state=APPLIED
and n1n2_dispatched=1. The E2E report separately records PFCP Session
Modification 52/53 and the N2 Modify Response / N1 Complete reaching the Host.
These are Development E2E observations, not production qualification.

## 2. Original semantic model

The source Skill has four nodes:

1. validate-modify-request — Precondition modify.request.admitted.
2. parse-n1 — Owner read/decode occurrence SSM.PARSE_N1_MODIFY;
   Postcondition modify.mas.n1_parsed.
3. apply-qos-delta — Owner Mutation occurrence UPN.MODIFY_QOS_DELTA;
   Postcondition modify.mas.qos_delta_applied.
4. verify-modify-completion — repeats both goal predicates as the terminal
   gate.

The exact target is carried from the Owner's decode output to the Mutation
arguments and compared field-by-field with the applied output. The Skill never
parses NAS or derives the QoS target.

## 3. YAML → Python mapping

| CA-SL source | Python experiment | Mapping status |
|---|---|---|
| Skill ID modify-pdu-session-mas | SKILL.md frontmatter unchanged | Mapped |
| modify.request.admitted | @check modify_request_admitted | Logic mapped; trusted SUPI accessor unresolved |
| parse-n1 | @node parse_n1 | Mapped |
| mas::SSM.PARSE_N1_MODIFY | ctx.observe(PARSE_N1_MODIFY, ...) | Corrected to Observation because source operation mapping marks it READ |
| modify.mas.n1_parsed | @check n1_modify_parsed + ctx.postcondition(..., observation=observed) | Mapped to current one-Observation API |
| apply-qos-delta | @node apply_qos_delta | Mapped |
| mas::UPN.MODIFY_QOS_DELTA | ctx.operation(MODIFY_QOS_DELTA, ...) | Stage mapped; canonical Capability object unavailable |
| modify.mas.qos_delta_applied | @check qos_delta_applied(applied, parsed) | Logic mapped; current Postcondition API cannot supply both inputs |
| verify-modify-completion | @node verify_modify_completion | Retained as explicit fail-closed design gap |
| limits.maxActions: 16 | no current Contract/Runtime equivalent | Unmapped; needs decision |

Node IDs use Python identifiers (validate_modify_request, parse_n1,
apply_qos_delta, verify_modify_completion). The source hyphenated IDs are
preserved in this mapping; Runtime Node identity will use the Python qualified
names under the merged architecture. This naming change must be treated as an
identity migration, not silently ignored.

### Read versus Operation

The source YAML uses an operation block for parse-n1, but the pinned Owner
mapping classifies SSM.PARSE_N1_MODIFY as READ. The Python migration therefore
uses ctx.observe(). UPN.MODIFY_QOS_DELTA remains ctx.operation() because it is
the Mutation occurrence. This is a semantic mapping based on the source's
Effect classification, not a cosmetic rename.

## 4. Blocking design gaps

### G1 — trusted subject facts

The source Precondition consumes context.supi, but SUPI is Host-authenticated
subject scope, not a user request field. The source Contract also declares
contextSchema as ca-context::urn:connectionagent:ca:context:subject:v1. The
merged Runtime design says the Demo has no separate context schema and describes
typed input plus Runtime-managed Invocation, but does not define a public
ExecutionContext accessor for Host-trusted subject facts. Do not add SUPI to
the user request or read it from untrusted input. The subject-context mapping
must be decided explicitly.

### G2 — Contract request type and canonical Capability references

The source Contract points at a JSON Schema file and names two MAS Capability
IDs: mas.ssm.n1.modify.parse and mas.upn.up.qos.delta. The Procedure refers to
the corresponding callable names SSM.PARSE_N1_MODIFY and
UPN.MODIFY_QOS_DELTA; the E2E evidence separately records backend operation
IDs and Owner operation names. These identity layers must not be collapsed.
The merged Runtime design requires request_schema: type | None and canonical
immutable Capability objects exported by the installed Owner/Provider package.
The pinned source does not provide a shared Python request type or published
canonical Capability object imports. Do not handwrite a second request model
or construct local Capability objects.

The proposed pdu_session.modify SelectionEvent type in when.py is an
authoring hypothesis only. The source defines the three Host-created
entryKind variants but does not define the Host event type. Confirm the
single event type with Host ingress before execution.

### G3 — Postcondition cannot express the source goal

The source goal compares two values: the Mutation output and the earlier
read/decode Observation. The current Runtime API defines
postcondition(check, observation=...) over only the latest successful
Observation from the current context. After the Mutation, the earlier
Observation's goal evidence is invalidated; the Skill declares no independent
post-Mutation read Capability; and passing the Mutation CallResult as an
Observation is not allowed by the architecture.

Consequently, the source goal cannot currently be recorded as a successful
Runtime Postcondition without changing the design. Two legitimate directions
need evaluation:

1. Add a narrowly typed way for a Postcondition to consume the current
   Operation result together with explicitly retained, Host-verified earlier
   facts, while preserving epoch/freshness and Evidence checks; or
2. Add a real read-only Owner Capability that independently observes the
   applied target, if the business goal is intentionally strengthened to
   target-state verification.

These options prove different claims. Do not silently upgrade
qos_delta_applied to target_state_verified.

### G4 — Outcome mapping

The legacy routes map operation DENIED to FAILED and OUTCOME_UNKNOWN
to SAFE_STOPPED; the legacy Postcondition routes map both FAIL and UNKNOWN to
SAFE_STOPPED. The merged Runtime design instead maps a known denial to
SAFE_STOPPED, a Check Verdict.FAIL to FAILED, a Check Verdict.UNKNOWN or
exception to UNRESOLVED, and an outstanding uncertain effect to UNRESOLVED.
The migration must follow the Runtime's central Outcome rules rather than
encode legacy terminal strings in Python. This is an intentional semantic
change and must be reviewed against the business meaning of each source route.

### G5 — Mutation Receipt boundary

The development E2E records the Modify Mutation as COMMITTED_NO_RECEIPT with
commit_proof=ABSENT. The merged Runtime design requires a verified Receipt for
a dispatched Mutation. This is a production qualification gap, not something
the Python Skill can repair. Do not treat the development output as production
commit evidence.

### G6 — action budget

The source Contract declares maxActions: 16. The merged SkillContract and
Runtime design do not yet define an equivalent action/Node budget. Decide
whether this is a required contract property, a Host/Runtime policy, or
unneeded for the prototype. Do not silently drop it.

### G7 — async continuation ownership

The source says N2 Modify Response / N1 Complete must resume the exact original
Run for the same SUPI / PSI / generation. This is Host/Owner continuation
behavior, not a second Skill entry. The syntax experiment records this boundary
but does not implement continuation, transport or correlation.

## 5. Test decision

No tests/ directory is added yet. The Runtime package and its stage API are
not implemented, so an executable pytest suite would either fake the Runtime
or test only trivial local functions while appearing to validate the Skill.
That would give misleading evidence.

Once the Runtime interfaces are implemented, add ordinary Skill-local pytest
tests for:

- Precondition admission / rejection and trusted-subject binding;
- read-only N1 decode result and malformed / non-GBR / multi-flow outcomes;
- exact six-field target binding with string equality;
- APPLIED, ALREADY, and PFCP_APPLIED_N1N2_FAILED behavior;
- Operation failure, denial, unknown effect, and Receipt handling;
- final Postcondition behavior under the selected G3 design.

The tests must use the real public Runtime API; no local Runtime stubs, Case DSL,
custom runner, or invented Provider exports.

## 6. Non-goals

- No Runtime implementation, Compiler, graph IR, compatibility layer or
  custom test runner.
- No Create / Release migration in this PR.
- No changes to ca-skills, OpenAMSM, MAS Owner, Provider, Host, or upstream
  source.
- No SBI / HTTP2 / NAS / NGAP transport or codec implementation.
- No Skill Studio work.
- No production DFX, sandbox, packaging system or deployment automation.

## 7. Review focus

Review the Python authoring surface against the pinned source semantics.
In particular, decide whether the G1–G7 gaps are correctly exposed, whether
parse_n1 should be an Observation, and whether Python is clearer than the
source YAML without hiding any behavior. This PR is not evidence that the
Skill can be executed by ca-runtime-next.
