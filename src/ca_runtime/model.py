"""Contracts between a bound Skill, the Runtime and the trusted Host."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Verdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class CallStatus(StrEnum):
    OK = "OK"
    FAILED = "FAILED"
    DENIED = "DENIED"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"


class RunStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    SAFE_STOPPED = "SAFE_STOPPED"
    UNRESOLVED = "UNRESOLVED"


class CommitState(StrEnum):
    COMMITTED = "COMMITTED"
    NOT_COMMITTED = "NOT_COMMITTED"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"


@dataclass(frozen=True, eq=False)
class Capability:
    owner_id: str
    capability_id: str
    callable_id: str
    mutation: bool


@dataclass(frozen=True)
class Subject:
    """Opaque Host-issued subject reference; Runtime does not interpret identity."""

    ref: str


@dataclass(frozen=True)
class Invocation:
    id: str
    event_type: str
    request: object
    subject: Subject
    # Positive Host budget; Runtime applies the Skill ceiling before dispatch.
    action_budget: int


@dataclass(frozen=True)
class Receipt:
    ref: str
    invocation_id: str
    call_id: int
    owner_id: str
    capability_id: str


@dataclass(frozen=True)
class MutationRecord:
    state: CommitState
    receipt: Receipt | None


@dataclass(frozen=True)
class EvidenceRef:
    ref: str
    guarantee: str


@dataclass(frozen=True)
class HostResult:
    """Host-validated response. An OK read attests its output for this call.

    A deduplication hit uses prior_mutation with the verified original Receipt
    and leaves mutation unset because this call was not submitted. ``dispatched``
    is False only when the Host confirms no requested external action was
    dispatched (for example, a pre-dispatch refusal or dedupe resolution); None
    is counted conservatively as dispatched.
    """

    status: CallStatus
    output: object = None
    evidence: tuple[EvidenceRef, ...] = ()
    mutation: MutationRecord | None = None
    reason: str | None = None
    prior_mutation: MutationRecord | None = None
    # False proves no requested action was dispatched; None is conservative.
    dispatched: bool | None = None


@dataclass(frozen=True, eq=False)
class CallResult:
    status: CallStatus
    output: object

    @property
    def outcome(self) -> "CallResult":
        return self


@dataclass(frozen=True)
class ExecutionOutcome:
    status: RunStatus
    reason: str | None
    mutations: tuple[MutationRecord, ...]
    prior_mutation: MutationRecord | None = None


Check = Callable[..., Verdict]


@dataclass(frozen=True)
class SkillContract:
    event_type: str
    request_schema: type | None
    capabilities: tuple[Capability, ...]
    goal_checks: tuple[Check, ...]
    # Optional positive Skill ceiling; Host budget remains authoritative.
    max_actions: int | None = None


class HostPort(Protocol):
    """Trusted validation and dispatch boundary for a single bound Run.

    The Host authenticates the Invocation, verifies scope and argument/result
    schemas, authorizes each dispatch, owns deduplication and reconciliation,
    and checks Owner proof before returning a mutation or evidence record.
    It enforces invocation.action_budget across Skill calls and Host-started
    Reconcile READs. A Skill call that dispatches no external action is reported
    with dispatched=False; internal Reconcile READs still consume Host budget.
    """

    def invoke(
        self,
        invocation: Invocation,
        capability: Capability,
        call_id: int,
        arguments: Mapping[str, object],
    ) -> HostResult: ...

    def verify_evidence(
        self,
        invocation: Invocation,
        capability: Capability,
        call_id: int,
        evidence: EvidenceRef,
    ) -> bool:
        """Check ownership, binding and freshness of this exact evidence."""
        ...
