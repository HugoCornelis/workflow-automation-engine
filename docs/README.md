# Documentation

[Project overview](../README.md) · [Installation](installation.md) · [Applications](applications.md)

Workflow captures executable **process knowledge**; Vigilia captures executable
**product knowledge**. Start with the guide that fits your objective; you need
not learn the other engine or the advanced processing system first.

[Executable knowledge lifecycle](executable-knowledge-lifecycle.md) explains how authoring, review, execution, evidence and publication fit together.

## Get started

- [Workflow user guide](user-guide/workflow.md): use existing procedures or create a shell-only project.
- [Vigilia user guide](user-guide/vigilia.md): specify and verify basic product behavior.
- [Executable knowledge authoring](user-guide/knowledge-authoring.md): create, preview, validate, edit and propose process and product knowledge.
- [Using both tools together](user-guide/using-workflow-and-vigilia.md): build, verify and diagnose a regression.
- [Original introductory examples](../README.md#getting-started-with-workflow): a small greeting exercise.

## Learn by doing

- [Technical tutorials](tutorials/README.md): implement extensions, compose workflows, develop specifications and exercise CPU, signal and statistical processing.
- [Demonstrations](demos/README.md): run self-contained examples, inspect retained evidence and explore interactive publications.
- [Executable documents](document-workflows.md): mark, select, validate, and run reviewed procedures in Markdown.

## Look up technical details

- [Reference index](reference/README.md): configuration, extension APIs, test specification and processing contracts.
- [Builtin Workflow command reference (PDF)](../workflow-engine-manual-builtin.pdf) ([RST source](../workflow-engine-manual-builtin.rst)).
- [Engineering and CI documentation](engineering/README.md): execution diagnostics, integrity, traceability and assurance.
- [Architecture and design records](design/README.md): rationale, implementation history, roadmap and audit.

A tutorial teaches a skill; a demonstration shows a capability. A reference
describes supported interfaces; an architecture record explains intent and
limitations. Native help is the immediate reference for the installed version.
Use source files from the same revision, not a manual from another release.

The checked-in builtin reference is a source-derived snapshot of the core and
package help handlers (not a project-specific native manual). Maintain it with
`python3 ci/documentation-manual.py --write` (Python ReportLab, Perl and
Poppler); check with `python3 ci/documentation-manual.py`. For live configured
help use `workflow builtin manual builtin` or the project launcher.
