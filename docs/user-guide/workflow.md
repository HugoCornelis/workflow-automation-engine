# `workflow` user guide

[Documentation](../README.md) · [Installation](../installation.md) · [`vigilia` user guide](vigilia.md)

Use `workflow` to replace repeatedly typing procedural commands with named,
discoverable operations. You do not need to program in Python or Perl.

For a generator-first approach, see [native knowledge authoring](knowledge-authoring.md).
The examples below deliberately expose the source format.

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
PROJECT-workflow TARGET OPERATION --help   # when the operation has a help handler
PROJECT-workflow TARGET OPERATION --interactions
PROJECT-workflow TARGET OPERATION --dry-run
```

Substitute actual names. Individual `--help` requires a help handler; a
shell-file operation can be discovered without one. `--interactions` shows
scheduled commands and roles;
`--dry-run` previews instead of executing. Not every legacy operation prints
a copyable shell command; use interactions for additional detail. A plugin
must respect the execution mode; review unfamiliar project code first.
With Bash completion installed, use Tab to discover targets and operations.

### Export a procedure as Bash

Use `--export-sh` to compile the selected, supported shell operations into a
standalone Bash script. Unlike `--dry-run`, which previews scheduled operations,
export produces an executable artifact that can be inspected, shared and run
without installing `workflow` at the destination. The source configuration
remains the authoritative process knowledge.

For an existing project, substitute the actual target and operation names:

```bash
PROJECT-workflow TARGET OPERATION --export-sh=procedure.sh
bash -n procedure.sh
./procedure.sh --help
./procedure.sh --dry-run
# After reviewing the script and its prerequisites:
./procedure.sh --verbose
```

The generated script uses Bash strict mode, is initially private (mode 0700),
and retains the external tools, files and other prerequisites of the procedure.
In particular, scheduling the invocation of an external script does not embed
that script's contents in the export. Generated dry-run displays shell source
without evaluating its operations; arbitrary plugin actions during planning
are outside that guarantee.

Without a role selector, export flattens the selected operations into a local
projection. Use `--export-role 0` to retain supported remote transports, or
`--export-role ROLE` to select one role for local replay in its environment.
Privilege escalation is omitted unless `--export-sudo` is requested. Include
available operation help with `--export-help-page` and annotations with
`--export-verbose`. Review the generated file for sensitive information before
sharing it. Runtime decisions made by Perl or Python during planning are not
translated into Bash.

For a concrete example see [execution and composition](../tutorials/workflow-execution-and-composition.md#export-and-replay-a-procedure).
The [resolved shell export contract](../design/workflow-shell-export.md)
describes supported operations, parameter overrides, limitations and the
verification strategy. Use independent `vigilia` specifications to verify
that the exported procedure produces the required results.

### View and export Markdown documents

The repository's `automation-workflow` configuration includes a Pandoc-based
PDF viewer. After installing the [automation configuration](../installation.md#install-the-repository-automation-configuration),
use `markdown view` for a local Markdown file:

```bash
automation-workflow markdown view document.md
automation-workflow markdown view document.md -- \
    --margin 1.5cm --paper-size a4 --font-size 10pt --line-spacing 1.0
```

The first invocation uses Pandoc's defaults or the document's YAML metadata.
The second explicitly overrides the corresponding settings. To set individual
margins, replace `--margin` with repeatable `--geometry` options:

```bash
automation-workflow markdown view document.md -- \
    --geometry top=1cm --geometry bottom=2cm \
    --geometry left=1.5cm --geometry right=1.5cm
```

For publication or automated generation, specify a PDF filename and optionally
suppress the viewer. This example selects XeLaTeX, which is useful when the
source contains Unicode characters:

```bash
automation-workflow markdown view document.md -- \
    --pdf-engine xelatex --toc --number-sections \
    --output document.pdf --no-view
```

Pandoc and a compatible LaTeX installation are required; Okular is only needed
for viewing. Without `--output`, the workflow retains the PDF in a unique
private temporary directory and prints its path. Delete the directory when it
is no longer needed. With `--output`, an existing PDF may be replaced.
See `automation-workflow markdown view --help` for the complete option list.
Use `--dry-run` before the option separator to inspect the scheduled command.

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

A shell-operation file is invoked as a single scheduled shell command. Its
shebang and contents determine the script's interpreter and behavior; the
interaction diagram shows the script invocation, not each internal statement.
The `# help:` comment documents its purpose for readers of the source file.
It does not register a `workflow` help handler.

<!-- workflow: id=artifact tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cat > wv-basic-shell-commands-data/examples_sh/sh_single_command.sh <<'SH'
#!/bin/sh
printf '%s' 'hello from workflow' > greeting.txt
# help: Generate the greeting artifact in the current directory.
SH
wv-basic-shell-workflow --help-workflows | grep -F "examples_sh sh_single_command"
grep -Fx "# help: Generate the greeting artifact in the current directory." \
    wv-basic-shell-commands-data/examples_sh/sh_single_command.sh
wv-basic-shell-workflow examples_sh sh_single_command --interactions
wv-basic-shell-workflow examples_sh sh_single_command --dry-run
test ! -e greeting.txt
wv-basic-shell-workflow examples_sh sh_single_command
test "$(cat greeting.txt)" = 'hello from workflow'
```
<!-- workflow: end -->

The operation is discoverable because of its filename and target directory.
Read the comment and script to learn its purpose; use interactions and dry run
to inspect its invocation without executing it. Individual `--help` is not
available for this shell operation alone. Editing the source changes what
gets loaded next time; do not reinstall a separate implementation symlink
on each edit.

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
with `printf '%s\n' ready` and a `# help: Show local status.` comment.
Discover it with `--help-workflows`, inspect and execute
`wv-basic-shell-workflow maintenance status`. The `workflow_add` builtin
creates shell, Perl and Python operations. To generate a separate Python
operation with help, try the following in the same project:

```bash
wv-basic-shell-workflow builtin workflow_templates
wv-basic-shell-workflow builtin workflow_add maintenance status_native -- \
    --command 'printf ready' --description 'Show local readiness' --preview
```

Remove `--preview` to write the operation and register it. Use
`wv-basic-shell-workflow builtin workflow_validate` to inspect registered
sources and `wv-basic-shell-workflow maintenance status_native --dry-run`
to inspect the registered operation before executing it. See
[knowledge authoring](knowledge-authoring.md) for imports, typed parameters,
interactive authoring, editing and optional AI proposals.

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

The native manual generator collects registered operation help handlers.
A shell-only target without such handlers does not supply operation entries
to that manual. Use the already generated `perl_examples` target to try the
manual generator without writing any Perl code. Its help handlers describe
the example operations; this command neither executes those examples nor
starts a viewer.

<!-- workflow: id=manual tags=tutorial,local,ci:smoke,ci:regression -->
```bash
wv-basic-shell-workflow builtin manual perl_examples -- \
    --no-output-pdf --no-view --no-include-interactions
manual=wv-basic-shell-volatile-data/dynamically-generated-manuals/wv-basic-shell-manual-perl_examples.rst
test -s "$manual"
grep -F "Operation: perl_examples single_command" "$manual"
test "$(cat greeting.txt)" = 'hello from workflow'
```
<!-- workflow: end -->

The manual command writes RST in the project's volatile manual directory.
With optional PDF tooling installed, run
`wv-basic-shell-workflow builtin manual perl_examples -- --no-view --no-include-interactions`
to generate a PDF without starting the default viewer. Review help first.
The [builtin command reference](../../workflow-engine-manual-builtin.rst)
documents the engine's own operations. For the shell-only procedures in
your project, keep the purpose, arguments and usage in the script comments
or a project README. To include them in native help and manuals, implement
a registered help handler as described in the
[programming reference](../reference/workflow-programming.md#help-and-completion).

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
produces the artifact; the [`vigilia` guide](vigilia.md) shows how.
