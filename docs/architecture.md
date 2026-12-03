# CA Runtime Next — Retired Architecture Record

> **Status: SUPERSEDED / NOT AN ACTIVE ARCHITECTURE (2026-12-03).**

This document previously described a Python-native Runtime executing procedure.py. That architecture is retired and must not be used for new CA implementation.

The only active deterministic authoring and execution path is:
- CA-SL 1.6.0 YAML;
- assurance/contract.yaml;
- assurance/procedure.yaml;
- assurance/predicates.yaml;
- CA Skill Compiler 3.0.0 / API /2;
- the existing ca-agent-next Host / Runtime consuming the compiled YAML Artifact.

No Python-native Runtime, procedure.py entry point, dynamically generated Python Procedure, dual execution path or compatibility fallback is allowed.

The old architecture is preserved in Git history and ADR 0001 solely to explain the rejected experiment. The executable prototype is removed by the retirement change tracked under [ca-agent-next#197](https://github.com/odango-chan/ca-agent-next/issues/197).
