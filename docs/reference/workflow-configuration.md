# `workflow` configuration reference

[Reference index](README.md) · [Basic guide](../user-guide/workflow.md)

This reference describes the normal source-based project layout. For an
executable example use
[feature-testing](../../vigilia/specifications/workflow-configurations/feature-testing/README.md)
and [the extension tutorial](../tutorials/workflow-extension-programming.md).

## Project identity and source layout

`workflow builtin project_start NAME` writes a project descriptor and a
configuration named `NAME-configuration`, companion data and operation sources.
The installed `NAME-workflow` launcher identifies the source configuration.
Use `NAME-workflow builtin configuration_directory_print` to locate source.
The default installation is source-based: do not copy implementation files
into user bin directories. The locator and launcher are required; historical
per-file implementation symlinks are optional. See
[installation and migration](../installation.md#optional-implementation-links).

| Source item | Responsibility |
| --- | --- |
| `workflow-project.pl` | Project identification |
| `NAME-configuration` | Project configuration; connects configuration data and roles |
| `NAME-configuration-data/targets.yml` | Target names, descriptions and documentation |
| `NAME-configuration-data/roles.yml` | Role declarations and execution contexts |
| `NAME-configuration-data/workflow_filenames.yml` | Registered Perl/Python implementation file names |
| `NAME-commands*` | Registered operation implementations |
| `NAME-commands-data/TARGET/OPERATION.sh` | Discoverable shell operation |
| `conf.NAME-workflow`, `conf.NAME-configuration` | Native colour rules |
| `NAME-volatile-data/` | Generated/manual/cache/private state, not canonical shared source |

Use `builtin target_add`, `builtin workflow_add` and `builtin role_add`
to create or update source metadata. Review their help and resulting diff.
For command imports, source-change previews, templates and validation, see
[knowledge authoring](../user-guide/knowledge-authoring.md).
See the [repository automation configuration](../../configured-workflows/automation-configuration)
and [its registry](../../configured-workflows/automation-configuration-data/workflow_filenames.yml).

## Targets

A normal targets document has a top-level `targets` mapping:

```yaml
targets:
  build:
    description: Build the product
    documentation: |
      Explain prerequisites and how the build operations fit together.
```

Descriptions are used for discovery. The optional documentation prose and
operation help become the target manual. A target declaration is not itself
an executable command. Use the actual registered operation name.
Inspect the [demo and documentation target definitions](../../configured-workflows/automation-configuration-data/targets.yml).

## Roles

A local role may look like:

```yaml
roles:
  laptop:
    name: laptop
    description: Local development
    localuser: 'yes'
```

Remote roles can specify SSH fields such as `ssh_server`, `ssh_user`,
`ssh_port`, `ssh_options` and a remote policy. Docker and tmux policies
are interpreted in the execution context and their names/conventions matter.
Review [role examples](../../vigilia/specifications/workflow-configurations/feature-testing/feature-testing-configuration-data/roles.yml)
and `builtin role_add --help` for current options. The fixture contains
test-only addresses and credentials; do not copy them into production.
Never put passwords/tokens in shared source. Test preview and reachability
before execution; loading reviewed project code is not isolation.

## Implementation registration

For a project named `example`, a Python source `example-commands-build.py`
can contain `build_prepare(argv)`, with matching help/completor functions.
The registry is of source files, not a second list of operation names:

```yaml
workflow_filenames:
  - example-commands-build.py
```

Do not replace unrelated registry entries when adding one. Shell operations
are discovered in the commands-data tree. Use `builtin workflow_filenames_known`
and `builtin workflow_locate` to inspect implementations (the latter concerns
Perl functions); inspect shell/Python files directly. The native engine's
source-based loading makes edits discoverable without implementation links.

## Loading, inspection and execution

A configured launcher selects a target/operation, loads registered code,
collects a schedule, and processes that schedule according to the requested
mode. Discovery, help, completion, interactions, dry-run and exports must
not have execution side effects. Plugin load-time code must therefore not
start processes or change files. For data-dependent stages use the
[local stage lifecycle](../workflow-local-stage-execution.md); it is a separate
Bash runtime, not a general role-aware scheduler.

See [programming interfaces](workflow-programming.md), [native colour](../workflow-native-colour.md)
and [Python cache semantics](../workflow-python-inline-cache.md).
