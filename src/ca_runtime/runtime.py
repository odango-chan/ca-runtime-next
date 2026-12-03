"""Execute one bound Procedure and record its governed stages."""

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import wraps

from .model import (
    CallResult,
    CallStatus,
    Capability,
    Check,
    CommitState,
    EvidenceRef,
    ExecutionOutcome,
    HostPort,
    HostResult,
    Invocation,
    MutationRecord,
    Receipt,
    RunStatus,
    SkillContract,
    Verdict,
)


@dataclass(frozen=True)
class CheckRecord:
    stage: str
    check: str
    node_index: int | None
    revision: int | None
    verdict: Verdict | None
    evidence: tuple[str, ...] = ()
    reason: str | None = None


@dataclass
class NodeRecord:
    index: int
    name: str
    parent_index: int | None
    status: str = "ACTIVE"


@dataclass(frozen=True)
class RunResult:
    outcome: ExecutionOutcome
    checks: tuple[CheckRecord, ...]
    nodes: tuple[NodeRecord, ...]
    actions_used: int
    action_budget: int


@dataclass(frozen=True)
class _Call:
    capability: Capability
    id: int
    result: CallResult
    output: object
    evidence: tuple[EvidenceRef, ...]
    observation: bool


_Binding = tuple[CallResult, str]
_FAILURE_PRIORITY = {
    RunStatus.FAILED: 0,
    RunStatus.SAFE_STOPPED: 1,
    RunStatus.UNRESOLVED: 2,
}
_CALL_FAILURE = {
    CallStatus.FAILED: RunStatus.FAILED,
    CallStatus.DENIED: RunStatus.SAFE_STOPPED,
    CallStatus.OUTCOME_UNKNOWN: RunStatus.UNRESOLVED,
}
_PRIOR_MUTATION_STATES = {
    "DUPLICATE_MUTATION": (CallStatus.FAILED, CommitState.COMMITTED),
    "RETRY_REQUIRED": (CallStatus.FAILED, CommitState.NOT_COMMITTED),
    "MUTATION_PENDING": (CallStatus.OUTCOME_UNKNOWN, CommitState.OUTCOME_UNKNOWN),
    "MUTATION_OUTCOME_UNKNOWN": (
        CallStatus.OUTCOME_UNKNOWN,
        CommitState.OUTCOME_UNKNOWN,
    ),
}


def _mark(function, kind):
    if getattr(function, "_ca_kind", None) is not None:
        raise ValueError("BINDING_ERROR: decorators are mutually exclusive")
    function._ca_kind = kind
    return function


def check(function):
    return _mark(function, "check")


def procedure(function):
    return _mark(function, "procedure")


def node(function):
    _mark(function, "node")

    @wraps(function)
    def execute(ctx, *args, **kwargs):
        return ctx._node(function, args, kwargs)

    return execute


class ExecutionContext:
    def __init__(self, host: HostPort, invocation: Invocation, contract: SkillContract):
        host_budget = invocation.action_budget
        skill_budget = contract.max_actions
        if type(host_budget) is not int or host_budget <= 0:
            raise ValueError("BINDING_ERROR: invalid Host action budget")
        if skill_budget is not None and (
            type(skill_budget) is not int or skill_budget <= 0
        ):
            raise ValueError("BINDING_ERROR: invalid Skill max_actions")
        self._action_budget = min(host_budget, skill_budget or host_budget)
        self._actions_used = 0
        self._host = host
        # HostPort receives the effective min(Host, Skill) budget, so its
        # internal Reconcile READs share the same ceiling.
        self._invocation = replace(invocation, action_budget=self._action_budget)
        self._contract = contract
        self._calls: dict[CallResult, _Call] = {}
        self._latest_observation: CallResult | None = None
        self._revision = 0
        self._goal_passes: set[Check] = set()
        self._had_goal_pass = False
        self._mutations: list[MutationRecord] = []
        self._prior_mutation: MutationRecord | None = None
        self._blocker: tuple[RunStatus, str] | None = None
        self._issued: list[tuple[ExecutionOutcome, int]] = []
        self._checks: list[CheckRecord] = []
        self._nodes: list[NodeRecord] = []
        self._active_node: int | None = None
        self._closed = False

    @property
    def input(self):
        return self._invocation.request

    @property
    def subject(self):
        return self._invocation.subject

    def capability(self, capability_id: str) -> Capability:
        """Return the exact canonical Capability declared by this Skill."""
        if not isinstance(capability_id, str) or not capability_id.strip():
            raise ValueError("BINDING_ERROR: invalid Capability ID")
        matches = [
            capability
            for capability in self._contract.capabilities
            if capability.capability_id == capability_id
        ]
        if len(matches) != 1:
            raise ValueError("BINDING_ERROR: Capability is not uniquely declared")
        return matches[0]

    def _block(self, status: RunStatus, reason: str):
        if (
            self._blocker is None
            or _FAILURE_PRIORITY[status] > _FAILURE_PRIORITY[self._blocker[0]]
        ):
            self._blocker = (status, reason)

    def _advance(self):
        self._revision += 1
        self._goal_passes.clear()

    def _node(self, function, args, kwargs):
        if self._closed:
            raise RuntimeError("Run has already ended")
        record = NodeRecord(
            len(self._nodes) + 1, function.__qualname__, self._active_node
        )
        self._nodes.append(record)
        self._active_node = record.index
        try:
            result = function(self, *args, **kwargs)
        except Exception:
            record.status = "ERROR"
            raise
        else:
            record.status = "BLOCKED" if self._blocker else "RETURNED"
            return result
        finally:
            self._active_node = record.parent_index

    def _validate_verdict_routes(self, on_fail, on_unknown):
        for route in (on_fail, on_unknown):
            if route is not None and (
                not isinstance(route, RunStatus) or route is RunStatus.SUCCEEDED
            ):
                self._block(RunStatus.FAILED, "INVALID_CHECK_FAILURE_ROUTE")
                return False
        return True

    def precondition(
        self, predicate: Check, *, on_fail=None, on_unknown=None, **arguments
    ) -> Verdict | None:
        if not self._validate_verdict_routes(on_fail, on_unknown):
            return None
        return self._evaluate(
            "PRECONDITION",
            predicate,
            (),
            arguments,
            on_fail=on_fail,
            on_unknown=on_unknown,
        )

    def observe(self, capability: Capability, *, failure_routes=None, **arguments):
        return self._call(
            capability, arguments, observation=True, failure_routes=failure_routes
        )

    def operation(self, capability: Capability, *, failure_routes=None, **arguments):
        return self._call(
            capability, arguments, observation=False, failure_routes=failure_routes
        )

    def _validated_call_failure_routes(self, routes):
        if routes is None:
            return {}
        valid_keys = {"NOT_COMMITTED", "FAILED", "OUTCOME_UNKNOWN", "DENIED"}
        if not isinstance(routes, Mapping) or any(
            key not in valid_keys
            or not isinstance(value, RunStatus)
            or value is RunStatus.SUCCEEDED
            for key, value in routes.items()
        ):
            self._block(RunStatus.FAILED, "INVALID_CALL_FAILURE_ROUTES")
            return None
        return dict(routes)

    def _call_failure_key(self, status, mutations, prior_mutation=None):
        if status is CallStatus.DENIED:
            return "DENIED"
        if status is CallStatus.OUTCOME_UNKNOWN:
            return "OUTCOME_UNKNOWN"
        if any(item.state is CommitState.NOT_COMMITTED for item in mutations) or (
            prior_mutation is not None
            and prior_mutation.state is CommitState.NOT_COMMITTED
        ):
            return "NOT_COMMITTED"
        return "FAILED"

    def _call(self, capability, arguments, *, observation, failure_routes=None):
        if self._closed or self._blocker:
            return CallResult(CallStatus.FAILED, None)
        routes = self._validated_call_failure_routes(failure_routes)
        if routes is None:
            return CallResult(CallStatus.FAILED, None)
        if not any(capability is allowed for allowed in self._contract.capabilities):
            self._block(RunStatus.FAILED, "UNDECLARED_CAPABILITY")
            return CallResult(CallStatus.FAILED, None)
        if capability.mutation == observation:
            self._block(RunStatus.FAILED, "INVALID_CAPABILITY_STAGE")
            return CallResult(CallStatus.FAILED, None)
        if self._actions_used >= self._action_budget:
            self._block(RunStatus.FAILED, "ACTION_BUDGET_EXCEEDED")
            return CallResult(CallStatus.FAILED, None)
        if not observation:
            self._advance()
            self._latest_observation = None

        call_id = len(self._calls) + 1
        mutation_count_before = len(self._mutations)
        prior_mutation_before = self._prior_mutation
        # Reserve one Skill-originated action. A Host may refund it only when
        # it confirms no requested external action was dispatched.
        self._actions_used += 1
        try:
            reply = self._host.invoke(self._invocation, capability, call_id, arguments)
        except Exception:
            reply = None
        if not isinstance(reply, HostResult):
            # Dispatch is uncertain after an exception or malformed response;
            # keep the reservation and fail closed.
            if capability.mutation:
                self._mutations.append(
                    MutationRecord(CommitState.OUTCOME_UNKNOWN, None)
                )
                key, default_status = "OUTCOME_UNKNOWN", RunStatus.UNRESOLVED
                reason, call_status = (
                    "HOST_DISPATCH_UNCERTAIN",
                    CallStatus.OUTCOME_UNKNOWN,
                )
            else:
                key, default_status = "FAILED", RunStatus.FAILED
                reason, call_status = "HOST_READ_FAILED", CallStatus.FAILED
            self._block(routes.get(key, default_status), reason)
            return CallResult(call_status, None)

        status, reason = reply.status, reply.reason
        if not isinstance(status, CallStatus):
            status, reason = CallStatus.OUTCOME_UNKNOWN, "INVALID_HOST_STATUS"
        if capability.mutation:
            status, reason = self._record_host_mutation(
                reply, capability, call_id, status, reason
            )
        elif reply.prior_mutation is not None:
            status, reason = CallStatus.FAILED, "INVALID_PRIOR_MUTATION"

        if reason in ("INVALID_HOST_STATUS", "INVALID_PRIOR_MUTATION"):
            self._block(RunStatus.UNRESOLVED, reason)
            return CallResult(CallStatus.OUTCOME_UNKNOWN, None)

        missing_mutation_proof = (
            capability.mutation
            and reply.mutation is None
            and reply.prior_mutation is None
            and status is not CallStatus.DENIED
            and not (status is CallStatus.FAILED and reply.dispatched is False)
        )
        if missing_mutation_proof or reason == "MUTATION_PROOF_UNAVAILABLE":
            self._block(
                RunStatus.UNRESOLVED, reason or "MUTATION_PROOF_UNAVAILABLE"
            )
            return CallResult(CallStatus.OUTCOME_UNKNOWN, None)

        if status is CallStatus.DENIED and (
            reply.dispatched is True
            or reply.mutation is not None
            or reply.prior_mutation is not None
            or reply.evidence
        ):
            if capability.mutation and reply.mutation is None:
                self._mutations.append(
                    MutationRecord(CommitState.OUTCOME_UNKNOWN, None)
                )
            self._block(RunStatus.UNRESOLVED, "INVALID_HOST_DISPATCH_ACCOUNTING")
            return CallResult(CallStatus.OUTCOME_UNKNOWN, None)

        if reply.prior_mutation is not None and reply.dispatched is True:
            self._block(RunStatus.UNRESOLVED, "INVALID_HOST_DISPATCH_ACCOUNTING")
            return CallResult(CallStatus.OUTCOME_UNKNOWN, None)

        if reply.dispatched is False:
            if (
                reply.mutation is not None
                or (status in (CallStatus.OK, CallStatus.OUTCOME_UNKNOWN)
                    and reply.prior_mutation is None)
                or reply.evidence
            ):
                self._block(RunStatus.UNRESOLVED, "INVALID_HOST_DISPATCH_ACCOUNTING")
                return CallResult(CallStatus.OUTCOME_UNKNOWN, None)
            self._actions_used -= 1
        elif reply.dispatched is not None and type(reply.dispatched) is not bool:
            self._block(RunStatus.UNRESOLVED, "INVALID_HOST_DISPATCH_ACCOUNTING")
            return CallResult(CallStatus.OUTCOME_UNKNOWN, None)

        if status is not CallStatus.OK:
            new_mutations = self._mutations[mutation_count_before:]
            new_prior_mutation = (
                self._prior_mutation
                if self._prior_mutation is not prior_mutation_before
                else None
            )
            key = self._call_failure_key(status, new_mutations, new_prior_mutation)
            self._block(routes.get(key, _CALL_FAILURE[status]), reason or status.value)
            return CallResult(status, None)

        snapshot = deepcopy(reply.output)
        result = CallResult(status, deepcopy(snapshot))
        self._calls[result] = _Call(
            capability, call_id, result, snapshot, tuple(reply.evidence), observation
        )
        if observation:
            self._advance()
            self._latest_observation = result
        return result

    def _record_host_mutation(self, reply, capability, call_id, status, reason):
        expected = (
            _PRIOR_MUTATION_STATES.get(reason) if isinstance(reason, str) else None
        )
        prior = reply.prior_mutation
        if prior is None and expected is None:
            return self._record_mutation(
                reply.mutation,
                capability,
                call_id,
                status,
                reason,
                dispatched=reply.dispatched,
            )
        if reply.mutation is None and self._valid_prior_mutation(
            prior, capability, call_id, status, expected
        ):
            self._prior_mutation = prior
            return status, reason
        # Preserve any verifiable current effect when a reply supplies both records.
        self._record_mutation(
            reply.mutation,
            capability,
            call_id,
            CallStatus.OUTCOME_UNKNOWN,
            "INVALID_PRIOR_MUTATION",
            dispatched=reply.dispatched,
        )
        return CallStatus.OUTCOME_UNKNOWN, "INVALID_PRIOR_MUTATION"

    def _valid_prior_mutation(self, prior, capability, call_id, status, expected):
        if (
            not isinstance(prior, MutationRecord)
            or not isinstance(prior.state, CommitState)
            or expected != (status, prior.state)
        ):
            return False
        receipt = prior.receipt
        return (
            self._receipt_matches_capability(receipt, capability)
            and isinstance(receipt.invocation_id, str)
            and bool(receipt.invocation_id)
            and type(receipt.call_id) is int
            and receipt.call_id > 0
            and (
                receipt.invocation_id != self._invocation.id
                or receipt.call_id < call_id
            )
        )

    def _receipt_matches_capability(self, receipt, capability):
        return (
            isinstance(receipt, Receipt)
            and isinstance(receipt.ref, str)
            and bool(receipt.ref)
            and receipt.owner_id == capability.owner_id
            and receipt.capability_id == capability.capability_id
        )

    def _record_mutation(
        self, mutation, capability, call_id, status, reason, *, dispatched=None
    ):
        if mutation is None:
            if status is CallStatus.DENIED:
                # A denial is a known pre-dispatch outcome.
                return status, reason
            if status is CallStatus.FAILED and dispatched is False:
                # A known failure before any requested external dispatch.
                return status, reason
            if status in (CallStatus.FAILED, CallStatus.OUTCOME_UNKNOWN):
                # Once dispatch may have happened, missing commit proof is
                # uncertainty, not a known failure.
                self._mutations.append(
                    MutationRecord(CommitState.OUTCOME_UNKNOWN, None)
                )
                return (
                    CallStatus.OUTCOME_UNKNOWN,
                    reason or "MUTATION_PROOF_UNAVAILABLE",
                )
        receipt = mutation.receipt if isinstance(mutation, MutationRecord) else None
        if (
            not self._receipt_matches_capability(receipt, capability)
            or receipt.invocation_id != self._invocation.id
            or type(receipt.call_id) is not int
            or receipt.call_id != call_id
            or not isinstance(mutation.state, CommitState)
        ):
            self._mutations.append(MutationRecord(CommitState.OUTCOME_UNKNOWN, None))
            return CallStatus.OUTCOME_UNKNOWN, "MUTATION_PROOF_UNAVAILABLE"
        if mutation.state is CommitState.OUTCOME_UNKNOWN:
            self._mutations.append(MutationRecord(CommitState.OUTCOME_UNKNOWN, receipt))
            return CallStatus.OUTCOME_UNKNOWN, reason
        self._mutations.append(mutation)
        if status is CallStatus.OK and mutation.state is not CommitState.COMMITTED:
            return CallStatus.FAILED, "MUTATION_NOT_COMMITTED"
        return status, reason

    def postcondition(
        self,
        predicate: Check,
        *,
        observation: CallResult | None = None,
        evidence: Mapping[str, _Binding] | None = None,
        goal: bool = True,
        on_fail=None,
        on_unknown=None,
    ) -> Verdict | None:
        if self._closed or self._blocker:
            return None
        if not self._validate_verdict_routes(on_fail, on_unknown):
            return None
        if (observation is None) == (evidence is None) or (
            evidence is not None and not evidence
        ):
            return self._record(
                "POSTCONDITION", predicate, None, (), "INVALID_POSTCONDITION_INPUT"
            )
        if getattr(predicate, "_ca_kind", None) != "check":
            return self._record(
                "POSTCONDITION", predicate, None, (), "INVALID_CHECK_CALLABLE"
            )
        if goal and predicate not in self._contract.goal_checks:
            return self._record(
                "POSTCONDITION", predicate, None, (), "UNDECLARED_GOAL_CHECK"
            )
        if observation is not None:
            record = self._calls.get(observation)
            if (
                record is None
                or not record.observation
                or observation is not self._latest_observation
            ):
                return self._record(
                    "POSTCONDITION",
                    predicate,
                    Verdict.UNKNOWN,
                    (),
                    "OBSERVATION_UNAVAILABLE",
                    on_unknown=on_unknown,
                )
            refs = tuple(self._verify_ref(record, item) for item in record.evidence)
            if not refs or any(ref is None for ref in refs):
                return self._record(
                    "POSTCONDITION",
                    predicate,
                    Verdict.UNKNOWN,
                    (),
                    "EVIDENCE_UNAVAILABLE",
                    on_unknown=on_unknown,
                )
            verdict = self._evaluate(
                "POSTCONDITION",
                predicate,
                (deepcopy(record.output),),
                {},
                refs,
                on_fail=on_fail,
                on_unknown=on_unknown,
            )
        else:
            arguments, refs = {}, []
            for name, (result, guarantee) in evidence.items():
                record = self._calls.get(result)
                ref = self._verified_ref(record, guarantee) if record else None
                if ref is None:
                    return self._record(
                        "POSTCONDITION",
                        predicate,
                        Verdict.UNKNOWN,
                        tuple(refs),
                        "EVIDENCE_UNAVAILABLE",
                        on_unknown=on_unknown,
                    )
                arguments[name] = deepcopy(record.output)
                refs.append(ref)
            verdict = self._evaluate(
                "POSTCONDITION",
                predicate,
                (),
                arguments,
                tuple(refs),
                on_fail=on_fail,
                on_unknown=on_unknown,
            )
        if goal and verdict is Verdict.PASS:
            self._had_goal_pass = True
            self._goal_passes.add(predicate)
        return verdict

    def _verified_ref(self, record: _Call, guarantee: str) -> str | None:
        for ref in record.evidence:
            if isinstance(ref, EvidenceRef) and ref.guarantee == guarantee:
                verified = self._verify_ref(record, ref)
                if verified is not None:
                    return verified
        return None

    def _verify_ref(self, record: _Call, ref: EvidenceRef) -> str | None:
        if (
            not isinstance(ref, EvidenceRef)
            or not isinstance(ref.ref, str)
            or not ref.ref
        ):
            return None
        try:
            verified = self._host.verify_evidence(
                self._invocation,
                record.capability,
                record.id,
                ref,
            )
        except Exception:
            return None
        return ref.ref if verified is True else None

    def _evaluate(
        self, stage, predicate, args, kwargs, refs=(), *, on_fail=None, on_unknown=None
    ):
        if self._closed or self._blocker:
            return None
        if getattr(predicate, "_ca_kind", None) != "check":
            return self._record(stage, predicate, None, refs, "INVALID_CHECK_CALLABLE")
        try:
            verdict = predicate(*args, **kwargs)
        except Exception:
            return self._record(
                stage,
                predicate,
                Verdict.UNKNOWN,
                refs,
                "CHECK_EXCEPTION",
                on_unknown=on_unknown,
            )
        if not isinstance(verdict, Verdict):
            return self._record(stage, predicate, None, refs, "INVALID_CHECK_RESULT")
        return self._record(
            stage, predicate, verdict, refs, on_fail=on_fail, on_unknown=on_unknown
        )

    def _record(
        self,
        stage,
        predicate,
        verdict,
        refs,
        reason=None,
        *,
        on_fail=None,
        on_unknown=None,
    ):
        if verdict is Verdict.UNKNOWN:
            self._block(on_unknown or RunStatus.UNRESOLVED, reason or "CHECK_UNKNOWN")
        elif verdict is not Verdict.PASS:
            self._block(on_fail or RunStatus.FAILED, reason or "CHECK_FAILED")
        self._checks.append(
            CheckRecord(
                stage,
                getattr(predicate, "__qualname__", "<invalid>"),
                self._active_node,
                self._revision if stage == "POSTCONDITION" else None,
                verdict,
                refs,
                reason,
            )
        )
        return verdict

    def _outcome(self, status, reason=None):
        return ExecutionOutcome(
            status, reason, tuple(self._mutations), self._prior_mutation
        )

    def _issue(self, status, reason=None):
        result = self._outcome(status, reason)
        self._issued.append((result, self._revision))
        return result

    def _goal_failure_reason(self) -> str | None:
        if all(goal in self._goal_passes for goal in self._contract.goal_checks):
            return None
        if self._had_goal_pass and not self._goal_passes:
            return "STALE_GOAL_CHECK"
        return "INCOMPLETE_GOAL_CHECKS"

    def succeed(self):
        if self._blocker is not None:
            return self.stop()
        if reason := self._goal_failure_reason():
            return self.fail(reason)
        return self._issue(RunStatus.SUCCEEDED)

    def fail(self, reason: str):
        self._block(RunStatus.FAILED, reason)
        return self.stop()

    def unknown(self, reason: str):
        self._block(RunStatus.UNRESOLVED, reason)
        return self.stop()

    def stop(self):
        if self._blocker is None:
            self._block(RunStatus.FAILED, "STOP_WITHOUT_BLOCKER")
        return self._issue(*self._blocker)

    def _finish(self, result):
        self._closed = True
        if self._blocker:
            outcome = self._outcome(*self._blocker)
        else:
            issued_revision = next(
                (rev for issued, rev in self._issued if issued is result), None
            )
            if issued_revision is None:
                outcome = self._outcome(RunStatus.FAILED, "INVALID_PROCEDURE_RETURN")
            elif issued_revision != self._revision:
                outcome = self._outcome(RunStatus.FAILED, "STALE_GOAL_CHECK")
            elif reason := self._goal_failure_reason():
                outcome = self._outcome(RunStatus.FAILED, reason)
            else:
                outcome = self._outcome(RunStatus.SUCCEEDED)
        return RunResult(
            outcome,
            tuple(self._checks),
            tuple(self._nodes),
            self._actions_used,
            self._action_budget,
        )


def run_procedure(
    entry: Callable[[ExecutionContext], ExecutionOutcome],
    *,
    host: HostPort,
    invocation: Invocation,
    contract: SkillContract,
    installed_capabilities: tuple[Capability, ...],
) -> RunResult:
    """Run an already selected Skill against a Host-validated Invocation."""
    if getattr(entry, "_ca_kind", None) != "procedure":
        raise ValueError("BINDING_ERROR: invalid Procedure")
    if type(invocation.action_budget) is not int or invocation.action_budget <= 0:
        raise ValueError("BINDING_ERROR: invalid Host action budget")
    if contract.max_actions is not None and (
        type(contract.max_actions) is not int or contract.max_actions <= 0
    ):
        raise ValueError("BINDING_ERROR: invalid Skill max_actions")
    if (
        invocation.event_type != contract.event_type
        or (contract.request_schema is None and invocation.request is not None)
        or (
            contract.request_schema is not None
            and type(invocation.request) is not contract.request_schema
        )
    ):
        raise ValueError("BINDING_ERROR: request does not match the Skill contract")
    if (
        not contract.goal_checks
        or len(set(contract.goal_checks)) != len(contract.goal_checks)
        or any(
            getattr(goal, "_ca_kind", None) != "check" for goal in contract.goal_checks
        )
    ):
        raise ValueError("BINDING_ERROR: invalid goal checks")
    if len({capability.capability_id for capability in contract.capabilities}) != len(
        contract.capabilities
    ) or len({capability.callable_id for capability in contract.capabilities}) != len(
        contract.capabilities
    ):
        raise ValueError("BINDING_ERROR: duplicate Capability or Callable")
    if any(
        not any(capability is canonical for canonical in installed_capabilities)
        for capability in contract.capabilities
    ):
        raise ValueError("BINDING_ERROR: noncanonical Capability")
    ctx = ExecutionContext(host, invocation, contract)
    try:
        outcome = entry(ctx)
    except Exception:
        outcome = ctx.fail("PROCEDURE_EXCEPTION")
    return ctx._finish(outcome)
