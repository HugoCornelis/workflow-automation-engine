# Technical reference

[Documentation index](../README.md) · [Beginner manuals](../user-guide/workflow.md)

Use these documents to look up contracts after learning the basic operation
of each engine. Follow the links to the detailed working examples and current
implementation; not every configuration field is valid in every context.

| Area | Reference |
| --- | --- |
| `workflow` project structure, targets, roles, loading | [Configuration](workflow-configuration.md) |
| Extension APIs, scheduling, completion, packages | [Programming](workflow-programming.md) |
| `workflow` shell export, role projection and runtime parameters | [Resolved shell export contract](../design/workflow-shell-export.md) |
| Native builtin command help | [PDF](../../workflow-engine-manual-builtin.pdf), [RST](../../workflow-engine-manual-builtin.rst) |
| `workflow` colour, stage execution, Python cache | [Colour](../workflow-native-colour.md), [local stages](../workflow-local-stage-execution.md), [Python cache](../workflow-python-inline-cache.md) |
| AI queries versus proposals | [AI query reference](../workflow-ai-queries-and-builtins.md) |
| Authoring interfaces and schema | [Command and option reference](knowledge-authoring.md), [Authoring guide](../user-guide/knowledge-authoring.md), [`vigilia` declarative schema](vigilia-authoring.schema.json) |
| `vigilia` configuration | [Configuration](vigilia-configuration.md) |
| Module, command and test declarations | [Specification language](vigilia-specifications.md), [module formats](../vigilia-test-module-file-formats.md) |
| Selection and prerequisites | [Tag query](../tag-query.md), [prerequisites](../test-specification-prerequisites.md) |
| Product manuals | [Specification manuals](../vigilia-specification-manuals.md) |
| Derivations, comparisons, graphs, parameter identity | [Processing](vigilia-processing.md) |
| Publications, collections, experiments | [Publication and experimentation](vigilia-publication.md) |
| Evidence, reports, CI and assurance | [Engineering index](../engineering/README.md) |

Use native `--help` for option syntax on the installed version.
The [design index](../design/README.md) distinguishes historical proposals
from current contracts.
