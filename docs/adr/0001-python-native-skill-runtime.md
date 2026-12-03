# ADR 0001: Python-native Skill execution (Superseded)

- **Status:** Superseded / Rejected as an active CA direction
- **Decision date:** 2026-12-02
- **Superseded:** 2026-12-03
- **Scope:** ca-runtime-next 0.x prototype only
- **Replacement authority:** CA-SL 1.6.0 YAML and ca-agent-next Host / Runtime
- **Tracking:** [ca-agent-next#197](https://github.com/odango-chan/ca-agent-next/issues/197)

## Historical context

The prototype explored whether ordinary Python syntax and a procedure.py entry point would be easier to author than the existing structured Contract / Procedure model. It demonstrated Node lifecycle and CA execution semantics using a separate Python package.

## Why the decision was superseded

The exploration was prematurely promoted into an independent Runtime and authoring convention before comparing it against the already published CA-SL 1.6.0 YAML Procedure model. The project then had two competing workflow descriptions, two execution contracts and unclear ownership of generation, validation and Runtime dispatch.

The original user priority was to first validate how a Procedure should be written, then decide whether a generator was needed, and only later consider a decision-model compromise. Creating a Python-native Runtime reversed that order and treated an experiment as a product decision.

## Current decision

- CA-SL 1.6.0 YAML is the sole Skill authoring language.
- assurance/procedure.yaml is the sole deterministic Procedure DAG.
- assurance/contract.yaml and assurance/predicates.yaml remain the corresponding YAML contracts.
- Compiler 3.0.0 / API /2 produces the Artifact consumed by the existing ca-agent-next Host / Runtime.
- Optional scripts/ Script Registry entries are local transform / predicate helpers only; they do not define Nodes, routes or workflow control flow.
- procedure.py, when.py / contract.py Python entry modules, generated Python Procedures, a Python-native Runtime, dual execution paths and compatibility fallback are not supported.

## Consequences

This repository no longer provides an active Runtime package. The Python implementation and its tests are removed. ADR 0001 and ADR 0002 remain as historical records; they do not authorize future Python-native implementation work.
