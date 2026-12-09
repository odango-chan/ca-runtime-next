"""Node-driven Python Skill execution without a custom AST frontend."""

from collections.abc import Mapping
from contextvars import ContextVar
from copy import deepcopy
from keyword import iskeyword
from types import ModuleType
from typing import NoReturn

from .model import (
    CallResult,
    CallStatus,
    Capability,
    ExecutionOutcome,
    HostPort,
    Invocation,
    RunStatus,
    SkillContract,
)
from .runtime import ExecutionContext, NodeRecord, RunResult

_ACTIVE_NODE_CONTEXT = ContextVar("ca_runtime_active_node_context", default=None)
_RESERVED_ALIASES = frozenset(
    {
        "entry",
        "function",
        "module_name",
        "name",
        "__doc__",
        "__name__",
        "__qualname__",
        "_ca_kind",
    }
)


class _NodeTransfer(BaseException):
    def __init__(self, target: "NodeRef"):
        self.target = target


class _NodeTerminal(BaseException):
    def __init__(self, outcome: ExecutionOutcome):
        self.outcome = outcome


class NodeRef:
    """A declared Node; output aliases resolve only inside its active Run."""

    __slots__ = ("function", "entry", "name", "module_name")

    def __init__(self, function, *, entry: bool = False):
        self.function = function
        self.entry = entry
        self.name = function.__name__
        self.module_name = function.__module__

    @property
    def __name__(self):
        return self.function.__name__

    @property
    def __qualname__(self):
        return self.function.__qualname__

    @property
    def __doc__(self):
        return self.function.__doc__

    @property
    def _ca_kind(self):
        return "node"

    def __call__(self, ctx, *args, **kwargs):
        if isinstance(ctx, NodeExecutionContext):
            raise RuntimeError("NODE_CONTROL_ERROR: use ctx.next(target)")
        return ctx._node(self.function, args, kwargs)

    def __getattr__(self, alias: str):
        if alias.startswith("__"):
            raise AttributeError(alias)
        context = _ACTIVE_NODE_CONTEXT.get()
        if context is None:
            raise AttributeError(
                f"Node output {self.name}.{alias} is only available during a Run"
            )
        return context._resolve_node_output(self.name, alias)


class UseResult:
    """A call result with framework status kept separate from business fields."""

    __slots__ = ("_call_result",)

    def __init__(self, result: CallResult):
        self._call_result = result

    @property
    def call_status(self) -> CallStatus:
        return self._call_result.status

    @property
    def call_result(self) -> CallResult:
        return self._call_result

    @property
    def output(self):
        return deepcopy(self._call_result.output)

    def __getattr__(self, field: str):
        if field.startswith("_"):
            raise AttributeError(field)
        output = self._call_result.output
        if isinstance(output, Mapping):
            if field not in output:
                raise AttributeError(field)
            return deepcopy(output[field])
        try:
            return deepcopy(getattr(output, field))
        except AttributeError as error:
            raise AttributeError(field) from error


def _decorate_node(function, *, entry: bool):
    if getattr(function, "_ca_kind", None) is not None:
        raise ValueError("BINDING_ERROR: decorators are mutually exclusive")
    function._ca_kind = "node"
    return NodeRef(function, entry=entry)


def node(function=None, *, entry: bool = False):
    """Declare a Node; exactly one module-level Node must use entry=True."""
    if function is None:
        return lambda target: _decorate_node(target, entry=entry)
    return _decorate_node(function, entry=entry)


class NodeExecutionContext(ExecutionContext):
    def __init__(
        self,
        host: HostPort,
        invocation: Invocation,
        contract: SkillContract,
        *,
        skill_module: ModuleType,
        allowed_nodes: frozenset[NodeRef],
    ):
        super().__init__(host, invocation, contract)
        self._skill_module = skill_module.__name__
        self._allowed_nodes = allowed_nodes
        self._active_node_name: str | None = None
        self._node_outputs: dict[str, dict[str, UseResult]] = {}

    def _node(self, function, args, kwargs):
        if self._closed:
            raise RuntimeError("Run has already ended")
        record = NodeRecord(
            len(self._nodes) + 1, function.__qualname__, self._active_node
        )
        self._nodes.append(record)
        previous_index = self._active_node
        previous_name = self._active_node_name
        self._active_node = record.index
        self._active_node_name = function.__name__
        try:
            result = function(self, *args, **kwargs)
        except _NodeTransfer:
            record.status = "TRANSFERRED"
            raise
        except _NodeTerminal:
            record.status = "TERMINATED"
            raise
        except Exception:
            record.status = "ERROR"
            raise
        else:
            record.status = "RETURNED"
            return result
        finally:
            self._active_node = previous_index
            self._active_node_name = previous_name

    def use(
        self,
        capability: Capability,
        *,
        bind: str,
        failure_routes=None,
        **arguments,
    ) -> UseResult:
        """Invoke READ or MUTATION through the existing Host-governed stages."""
        if self._active_node_name is None:
            self.fail("USE_OUTSIDE_NODE")
        if (
            not isinstance(bind, str)
            or not bind.isidentifier()
            or iskeyword(bind)
            or bind in _RESERVED_ALIASES
        ):
            self.fail("INVALID_NODE_OUTPUT_BINDING")
        outputs = self._node_outputs.setdefault(self._active_node_name, {})
        if bind in outputs:
            self.fail("DUPLICATE_NODE_OUTPUT_BINDING")

        if capability.mutation:
            result = self.operation(
                capability, failure_routes=failure_routes, **arguments
            )
        else:
            result = self.observe(
                capability, failure_routes=failure_routes, **arguments
            )
        wrapped = UseResult(result)
        outputs[bind] = wrapped
        return wrapped

    def _resolve_node_output(self, node_name: str, alias: str) -> UseResult:
        try:
            return self._node_outputs[node_name][alias]
        except KeyError as error:
            raise AttributeError(
                f"BINDING_ERROR: unavailable Node output {node_name}.{alias}"
            ) from error

    def next(self, target: NodeRef) -> NoReturn:
        """Transfer control immediately; statements after this call do not run."""
        if self._active_node_name is None:
            self.fail("NEXT_OUTSIDE_NODE")
        if not isinstance(target, NodeRef) or target not in self._allowed_nodes:
            self.fail("INVALID_NODE_TARGET")
        raise _NodeTransfer(target)

    def succeed(self) -> NoReturn:
        if self._blocker is not None:
            self.stop()
        if reason := self._goal_failure_reason():
            self.fail(reason)
        raise _NodeTerminal(self._issue(RunStatus.SUCCEEDED))

    def fail(self, reason: str) -> NoReturn:
        self._block(RunStatus.FAILED, reason)
        self.stop()

    def unknown(self, reason: str) -> NoReturn:
        self._block(RunStatus.UNRESOLVED, reason)
        self.stop()

    def stop(self) -> NoReturn:
        if self._blocker is None:
            self._block(RunStatus.FAILED, "STOP_WITHOUT_BLOCKER")
        raise _NodeTerminal(self._issue(*self._blocker))


def _discover_nodes(skill_module: ModuleType):
    if not isinstance(skill_module, ModuleType):
        raise ValueError("BINDING_ERROR: expected an imported Skill module")
    candidates = {
        value
        for value in vars(skill_module).values()
        if isinstance(value, NodeRef) and value.module_name == skill_module.__name__
    }
    if not candidates:
        raise ValueError("BINDING_ERROR: Skill module has no declared Nodes")
    names = [candidate.name for candidate in candidates]
    if len(names) != len(set(names)):
        raise ValueError("BINDING_ERROR: duplicate Node names")
    entries = [candidate for candidate in candidates if candidate.entry]
    if len(entries) != 1:
        raise ValueError("BINDING_ERROR: expected exactly one @node(entry=True)")
    return entries[0], frozenset(candidates)


def run_nodes(
    skill_module: ModuleType,
    *,
    host: HostPort,
    invocation: Invocation,
    contract: SkillContract,
    installed_capabilities: tuple[Capability, ...],
) -> RunResult:
    """Run the unique entry Node and follow explicit ctx.next transfers."""
    entry, allowed_nodes = _discover_nodes(skill_module)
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

    context = NodeExecutionContext(
        host,
        invocation,
        contract,
        skill_module=skill_module,
        allowed_nodes=allowed_nodes,
    )
    current = entry
    final_outcome: ExecutionOutcome
    token = _ACTIVE_NODE_CONTEXT.set(context)
    try:
        while True:
            try:
                context._node(current.function, (), {})
            except _NodeTransfer as transfer:
                current = transfer.target
            except _NodeTerminal as terminal:
                final_outcome = terminal.outcome
                break
            except Exception:
                try:
                    context.fail("NODE_EXCEPTION")
                except _NodeTerminal as terminal:
                    final_outcome = terminal.outcome
                break
            else:
                try:
                    context.fail("NODE_RETURNED_WITHOUT_TRANSFER")
                except _NodeTerminal as terminal:
                    final_outcome = terminal.outcome
                break
    finally:
        _ACTIVE_NODE_CONTEXT.reset(token)
    return context._finish(final_outcome)
