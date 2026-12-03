"""In-process, one-shot correlation for callbacks validated by Host ingress."""

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from threading import TIMEOUT_MAX, Condition
from time import monotonic


class CallbackKind(StrEnum):
    N2_SETUP_RESPONSE = "N2_SETUP_RESPONSE"
    N1_RELEASE_COMPLETE = "N1_RELEASE_COMPLETE"
    N2_RELEASE_RESPONSE = "N2_RELEASE_RESPONSE"


class DeliveryStatus(StrEnum):
    ACCEPTED = "ACCEPTED"
    DUPLICATE = "DUPLICATE"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"


class WaitStatus(StrEnum):
    READY = "READY"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class SessionScope:
    resource_ref: str
    supi: str
    psi: int
    generation: int


@dataclass(frozen=True)
class ContinuationBinding:
    invocation_id: str
    run_id: str
    trigger_event_id: str
    step: str
    transaction_ref: str
    session: SessionScope
    transaction_generation: int | None = None


@dataclass(frozen=True)
class VerifiedCallback:
    """Host ingress must authenticate, decode and bind the source before use."""

    binding: ContinuationBinding
    kind: CallbackKind
    evidence_ref: str
    pti: int | None = None


@dataclass(frozen=True)
class ContinuationResult:
    status: WaitStatus
    callbacks: tuple[VerifiedCallback, ...] = ()


class Continuation:
    """One bounded wait owned by a Host and consumed by the original Run.

    Host creates the wait before publishing the command that enables callbacks.
    It resolves the active wait from its trusted ingress state and passes the
    independently validated binding to deliver(). A wait is used once.
    """

    def __init__(
        self,
        binding: ContinuationBinding,
        expected: tuple[CallbackKind, ...],
        *,
        timeout: float,
        release_pti: int | None = None,
    ):
        if (
            not expected
            or not all(isinstance(kind, CallbackKind) for kind in expected)
            or len(set(expected)) != len(expected)
        ):
            raise ValueError("Expected callback kinds must be nonempty and unique")
        if not isfinite(timeout) or not 0 < timeout <= TIMEOUT_MAX:
            raise ValueError("Timeout must be positive and bounded")
        requires_pti = CallbackKind.N1_RELEASE_COMPLETE in expected
        if requires_pti and (
            type(release_pti) is not int or not 1 <= release_pti <= 254
        ):
            raise ValueError("A Release Complete wait requires the command PTI")
        if not requires_pti and release_pti is not None:
            raise ValueError("Release PTI requires an N1 Release Complete wait")

        self._binding = binding
        self._expected = tuple(expected)
        self._release_pti = release_pti
        self._deadline = monotonic() + timeout
        self._condition = Condition()
        self._callbacks: dict[CallbackKind, VerifiedCallback] = {}
        self._result: ContinuationResult | None = None
        self._claimed = False

    def deliver(self, callback: VerifiedCallback) -> DeliveryStatus:
        """Record a matching callback at most once, without starting a Run."""
        with self._condition:
            self._expire()
            if self._result is not None:
                return DeliveryStatus.CLOSED
            if (
                callback.binding != self._binding
                or not isinstance(callback.kind, CallbackKind)
                or callback.kind not in self._expected
                or not callback.evidence_ref
                or (
                    callback.kind is CallbackKind.N1_RELEASE_COMPLETE
                    and (
                        type(callback.pti) is not int
                        or callback.pti != self._release_pti
                    )
                )
            ):
                return DeliveryStatus.REJECTED
            previous = self._callbacks.get(callback.kind)
            if previous is not None:
                return (
                    DeliveryStatus.DUPLICATE
                    if previous == callback
                    else DeliveryStatus.REJECTED
                )
            self._callbacks[callback.kind] = callback
            if len(self._callbacks) == len(self._expected):
                self._result = ContinuationResult(
                    WaitStatus.READY,
                    tuple(self._callbacks[kind] for kind in self._expected),
                )
                self._condition.notify_all()
            return DeliveryStatus.ACCEPTED

    def wait(self) -> ContinuationResult:
        with self._condition:
            if self._claimed:
                raise RuntimeError("Continuation has already been consumed")
            self._claimed = True
            while self._result is None:
                self._expire()
                if self._result is None:
                    self._condition.wait(max(0, self._deadline - monotonic()))
            return self._result

    def cancel(self) -> bool:
        with self._condition:
            self._expire()
            if self._result is not None:
                return False
            self._close(WaitStatus.CANCELLED)
            return True

    def _expire(self):
        if self._result is None and monotonic() >= self._deadline:
            self._close(WaitStatus.TIMED_OUT)

    def _close(self, status: WaitStatus):
        self._callbacks.clear()
        self._result = ContinuationResult(status)
        self._condition.notify_all()
