# Repository Governance — Retired Prototype

## Project status

CA Runtime Next is a retired 0.x technical prototype. Its Python-native Procedure Runtime was superseded on 2026-12-03 by the CA-SL 1.6.0 YAML-only decision recorded in [ca-agent-next#197](https://github.com/odango-chan/ca-agent-next/issues/197).

This repository is retained only for historical ADRs and decision provenance. It is not an active Runtime, package, dependency or compatibility target. Do not add executable code or new Python-native Skill authoring work here.

## Historical records

- ADR 0001 records the Python-native prototype and why it was superseded.
- ADR 0002 records a prototype boundary amendment; it does not revive the prototype.

The active CA implementation is owned by ca-agent-next and uses CA-SL 1.6.0 YAML, Compiler 3.0.0 / API /2 and the existing Host / Runtime. Skill-local scripts are helpers only, not a second Procedure language.

## Changes to this archive

Use a focused PR for corrections to historical records. Do not merge or publish any change that reintroduces an executable Runtime or Python-native Procedure path.
