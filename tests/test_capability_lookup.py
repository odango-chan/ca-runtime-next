from ca_runtime import (
    Capability,
    Invocation,
    RunStatus,
    SkillContract,
    Subject,
    Verdict,
    check,
    procedure,
    run_procedure,
)

READ = Capability("test-owner", "test.read", "TEST.READ", False)


@check
def goal():
    return Verdict.PASS


@procedure
def resolve_declared(ctx):
    assert ctx.capability("test.read") is READ
    return ctx.fail("LOOKUP_COMPLETE")


@procedure
def resolve_undeclared(ctx):
    ctx.capability("test.not-declared")
    return ctx.fail("SHOULD_NOT_RUN")


def invocation():
    return Invocation(
        "lookup-run",
        "test.capability",
        None,
        Subject("test-subject"),
        8,
    )


def contract(capabilities=(READ,)):
    return SkillContract("test.capability", None, capabilities, (goal,))


def run(entry, bound_contract=None, installed=(READ,)):
    return run_procedure(
        entry,
        host=object(),
        invocation=invocation(),
        contract=bound_contract or contract(),
        installed_capabilities=installed,
    )


def test_context_resolves_exact_declared_capability():
    result = run(resolve_declared)
    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "LOOKUP_COMPLETE"


def test_context_rejects_undeclared_capability():
    result = run(resolve_undeclared)
    assert result.outcome.status is RunStatus.FAILED
    assert result.outcome.reason == "PROCEDURE_EXCEPTION"


def test_contract_rejects_duplicate_capability_id():
    duplicate = Capability("test-owner", "test.read", "TEST.READ.ALIAS", False)
    with_error = contract((READ, duplicate))
    try:
        run(resolve_declared, bound_contract=with_error, installed=(READ, duplicate))
    except ValueError as error:
        assert str(error) == "BINDING_ERROR: duplicate Capability or Callable"
    else:
        raise AssertionError("duplicate Capability IDs must fail binding")


def test_contract_requires_canonical_object_identity():
    lookalike = Capability("test-owner", "test.read", "TEST.READ", False)
    try:
        run(resolve_declared, installed=(lookalike,))
    except ValueError as error:
        assert str(error) == "BINDING_ERROR: noncanonical Capability"
    else:
        raise AssertionError("noncanonical Capability objects must fail binding")
