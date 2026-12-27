# Workflow user guide

[Documentation](../README.md) · [Installation](../installation.md) · [Vigilia user guide](vigilia.md)

Use Workflow to replace repeatedly typing procedural commands with named,
discoverable operations. You do not need to program in Python or Perl.

## 1. Run an existing project

Install the native engine, review the project configuration (including roles
and commands), and from its source directory run
`workflow builtin configuration_install -- --commands --no-bash-completion`.
Keep the source directory available. The project launcher is normally
`PROJECT-workflow`; put your user bin directory on PATH. On an existing
installation use the project's name, not the literal example `PROJECT`.

| Concept | Meaning |
| --- | --- |
| Project | A named collection of engineering procedures |
| Target | A group of related operations, for example build |
| Operation | A named procedure under a target, for example prepare |
| Role | Execution context, for example local or a configured remote host |

```bash
PROJECT-workflow --help-targets
PROJECT-workflow --help-workflows
PROJECT-workflow TARGET OPERATION --help
PROJECT-workflow TARGET OPERATION --interactions
PROJECT-workflow TARGET OPERATION --dry-run
```

Substitute actual names. `--interactions` shows scheduled commands and roles;
`--dry-run` previews instead of executing. Not every legacy operation prints
a copyable shell command; use interactions for additional detail. A plugin
must respect the execution mode; review unfamiliar project code first.
With Bash completion installed, use Tab to discover targets and operations.

## 2. Create and run your own local project

Use a fresh directory and a project name not already installed in your account.
The example uses `wv-basic-shell`. Run the following marked blocks in sequence,
from a new empty directory (or use the [document runner](../document-workflows.md#operations)
with its disposable HOME and working directory).

<!-- workflow: id=project tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-basic-shell
workflow builtin configuration_install -- --commands --no-bash-completion \
    --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-basic-shell-workflow --help-targets
wv-basic-shell-workflow --help-workflows
wv-basic-shell-workflow examples_sh sh_single_command --dry-run
wv-basic-shell-workflow examples_sh sh_single_command
```
<!-- workflow: end -->

The last command prints the generated example. Nothing remote is required.

## 3. Replace an example with useful process knowledge

A shell-operation file is a sequence of scheduled commands with supported
annotations; it is not an arbitrary shell script with guaranteed persistent
shell state across commands or roles. Keep a multi-step shell program in a
separate reviewed script and schedule its invocation if you need that behavior.

<!-- workflow: id=artifact tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cat > wv-basic-shell-commands-data/examples_sh/sh_single_command.sh <<'SH'
#!/bin/sh
printf '%s' 'hello from workflow' > greeting.txt
# help: Generate the greeting artifact in the current directory.
SH
wv-basic-shell-workflow examples_sh sh_single_command --help
wv-basic-shell-workflow examples_sh sh_single_command --interactions
wv-basic-shell-workflow examples_sh sh_single_command --dry-run
test ! -e greeting.txt
wv-basic-shell-workflow examples_sh sh_single_command
test "$(cat greeting.txt)" = 'hello from workflow'
```
<!-- workflow: end -->

The generated help annotation makes the operation discoverable. Editing the
source changes what gets loaded next time; do not reinstall a separate
implementation symlink on each edit.

## 4. Organize targets and operations

To create a new group of shell operations in this project, review:

```bash
wv-basic-shell-workflow builtin target_add --help
wv-basic-shell-workflow builtin target_add maintenance 'Local maintenance' -- --install-commands-sh
```

This creates target metadata and example shell files under
`wv-basic-shell-commands-data/maintenance/`. Inspect the example files;
do not execute the generated remote examples without configuring their roles.
For a new local operation, add a file `status.sh` in that directory, for example
with `printf '%s\n' ready` and a `# help: Show local status.` annotation.
Discover it with `--help-workflows`, inspect and execute
`wv-basic-shell-workflow maintenance status`. The `workflow_add` builtin
creates Perl/Python operations; use its help for that more advanced path.

## 5. Arguments and execution contexts

Operation arguments follow the operation name; options after a standalone
`--` belong to the operation instead of being interpreted as engine options
where the operation interface uses that separator. Read each operation's help.
For a simple shell-only task, fixed commands or invocation of a dedicated
script with fixed arguments are enough. For general validated user arguments
and completion, proceed to [the parameterized extension example](../tutorials/workflow-extension-programming.md#2-implement-arguments-help-and-completion-in-python).
Quote shell data, never evaluate untrusted text, and keep credentials outside
shared project files.

Roles separate a procedure from its execution context. Local is sufficient for
this guide. Review `*-configuration-data/roles.yml` and
`builtin role_add --help` before using SSH, Docker or tmux.
See [execution and composition](../tutorials/workflow-execution-and-composition.md).

## 6. Share and document a procedure

Put the reviewed project source (configuration, target/role definitions, source
registry and command files) in Git. Ignore volatile data, caches, personal paths
and secrets. A colleague clones the repository and installs its configuration
as in section 1. Source-based loading is the default.

<!-- workflow: id=manual tags=tutorial,local,ci:smoke,ci:regression -->
```bash
wv-basic-shell-workflow builtin manual examples_sh -- \
    --no-output-pdf --no-view --no-include-interactions
```
<!-- workflow: end -->

The manual command writes RST in the project's volatile manual directory.
With optional PDF tooling installed, run
`wv-basic-shell-workflow builtin manual examples_sh -- --no-view`
to generate a PDF without starting the default viewer. Review help first.
The [builtin command reference](../../workflow-engine-manual-builtin.rst)
documents the engine's own operations.

## 7. Diagnose problems

| Symptom | First check |
| --- | --- |
| Launcher not found | PATH, project configuration installation and engine path |
| Target or operation missing | Source registry, target definition and help inventory |
| Dry run shows a different context | Role selection and interactions |
| Output unexpectedly changed | Use the actual external command's diagnostics; preview the procedure |
| Remote command cannot connect | Review role and credentials; do not retry against unknown hosts |
| PDF viewer cannot start | Use --no-view; install optional Pandoc/LaTeX tooling for PDF |

Do not treat dry-run as a sandbox. Keep tests independent of the process that
produces the artifact; the [Vigilia guide](vigilia.md) shows how.
