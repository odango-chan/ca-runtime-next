# CA Runtime Next — Retired Prototype

> **Status: RETIRED / SUPERSEDED (2026-12-03).**
>
> This repository's Python-native Skill Runtime and procedure.py authoring path are no longer an active CA implementation direction. The executable prototype is being removed. ADRs remain only as historical decision records.

## Current CA direction

- Skill authoring: CA-SL 1.6.0 YAML only.
- Deterministic Procedure: assurance/procedure.yaml.
- Contract / Predicates: assurance/contract.yaml and assurance/predicates.yaml.
- Compiler: CA Skill Compiler 3.0.0 / API /2.
- Execution: the existing ca-agent-next Host / Runtime and its YAML Artifact path.
- Owner: owner-mas-1.6.0.
- No procedure.py, Python-native Runtime, generated Python Procedure, dual authoring path, compatibility fallback, or automatic migration.

The optional CA-SL 1.6.0 scripts/ Script Registry is not a second Procedure language. It may expose only Skill-local transform / predicate helpers under the language and Host Script Runner contract; it does not define workflow control flow or a Runtime.

## Why this repository is retired

The prototype explored whether ordinary Python would be easier to author than the existing YAML Procedure. That exploration was prematurely promoted into a separate Runtime and package convention without first comparing it against the already published CA-SL 1.6.0 YAML execution model. The result would have been two authoring formats and two Runtime paths. The central decision now rejects that split.

See [ca-agent-next#197](https://github.com/odango-chan/ca-agent-next/issues/197) for the reset, root-cause record and cross-repository cleanup plan.

## Historical records

- [ADR 0001](docs/adr/0001-python-native-skill-runtime.md): Python-native prototype decision, now superseded.
- [ADR 0002](docs/adr/0002-python-skill-call-evidence-and-continuation.md): prototype boundary amendment, historical only.

This repository is not a dependency of ca-agent-next, ca-skills, ca-client-tools or env-5gc-sim. Do not add new implementation work here. Do not use its old package, tests or Skill layout as a compatibility target.
