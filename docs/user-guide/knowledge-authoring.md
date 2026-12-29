# Executable knowledge authoring

`workflow` encodes process knowledge; `vigilia` encodes product knowledge. Authoring
produces native source, not a second runtime representation. Generate a proposal,
inspect it, validate, review the Git diff, accept the source and only then execute
or verify it. Use a disposable trusted project for experimentation.

For a complete exercise starting from an empty directory, follow the
[executable authoring tutorial](../tutorials/knowledge-authoring.md).

For a compact matrix of write, execution and API boundaries, see the
[authoring reference](../reference/knowledge-authoring.md).

## `workflow`

Start with an existing installed project launcher (called `demo-workflow` here)
and an existing target `build`. Discover templates and create a proposal:

```bash
demo-workflow builtin workflow_templates
demo-workflow builtin workflow_add build kernel -- \
    --command 'make defconfig' --command 'make -j8' \
    --description 'Build the kernel' --preview
```

Remove `--preview` to write the implementation and, for new Python/Perl
files, the registry. `--output-json` returns the applied change plan;
`--editor` opens the implementation after writing (`WORKFLOW_EDITOR` or `vi`).
These two options cannot be combined when applying changes. Authoring
`--preview` shows the proposed source changes; execution `--dry-run` inspects
a registered procedure instead of running it.
An existing registered Python/Perl file can be selected with `--filename` instead
of `--py` (the default) or `--pl`. `--sh` creates an executable native shell file,
not a registered Python/Perl plugin; a shell source comment is not native help.
Use one input source and one implementation format per invocation.
Commands are preserved as provided. For a complete Bash procedure use
`--from-file`, `--from-stdin` or `--from-document FILE --workflow-id ID`; these
schedule one `bash -c` invocation rather than splitting shell control flow.
`--sh` instead preserves an entire input script. `--bash-history 12-18,21`
selects physical lines from `~/.bash_history`, not necessarily the current
interactive history. Review timestamps, multiline commands and sensitive values
before importing.
`--role NAME` uses a configured role in a generated Python/Perl implementation;
it cannot be combined with `--sh`.
Document extraction uses the existing Markdown workflow parser (standard install
prefix or source checkout); review the imported source to avoid duplicate knowledge.

Parameterized Python operations can provide a typed argument parser, help and
completion with no custom parser boilerplate:

```bash
demo-workflow builtin workflow_add build kernel -- \
    --template parameterized --parameter jobs:integer:8 \
    --command 'make -j"$jobs"' --preview
```

Each command receives shell-quoted environment assignments; use quoted shell
variables, not `eval`. Shell scope across scheduled commands is not guaranteed.
The remote, Docker and tmux templates require an existing role. Other domain
patterns accept explicit commands; they do not invent a build, verification or
publication procedure. `workflow_author` is a line-oriented wizard (preview by
default; `--apply` writes). `workflow_edit SOURCE.py` opens and validates a source
file. `workflow_validate` checks registered sources, or accepts explicit source
relative filenames; `--trusted-perl` permits compile-time Perl code to run.

## `vigilia`

From a configured library, create a module and add an independently established
requirement. New modules are file-structured YAML by default: a `summary.yml`
with one file per command under `command_definitions/`. For a minimal local
configuration, see the [`vigilia` getting-started example](../../README.md#getting-started-with-vigilia).
Run these commands from the configured project directory, with its specification
library already present, and choose a new module name.

```bash
vigilia module-create basics 'Basic behaviour'
vigilia templates
vigilia command-add basics --command 'printf hello' \
    --description 'Greeting is hello' --expect-exact hello \
    --expect-exit-code 0 --requirement REQ-1 --preview
```

Remove `--preview` from `command-add` to write the command definition. With the
standard `vigilia/specifications` library, the result is:

```text
vigilia/specifications/basics/
├── summary.yml
└── command_definitions/
    └── 100_greeting-is-hello.yml
```

A module creation by itself makes an empty `command_definitions/` directory. Add
at least one command before sharing the module in Git, which does not track
empty directories. Explicit `--file-structured` selects the same default; use
`--standalone` (or the compatible `--no-file-structured`) for a single YAML file:

```bash
vigilia module-create compact 'Compact example' --standalone
```

Do not combine the format selectors. Existing modules retain their format;
`command-add` and `command-update` discover either layout. For module creation,
`--preview` and `--output-json` both preview without writing, and `--output-yaml`
previews in YAML. For `command-add`, `--output-json` instead reports an applied
change unless preview is also requested. `--test-prefix` applies only to
file-structured modules.

`--expect-text` searches literal output, `--expect-regex` matches a pattern,
and `--expect-from-file` reads an independent exact reference. Exact assertions
compare the entire remaining combined pseudo-terminal stream, not just stdout.
`--expect-file` and `--reference-file` compare artifacts; use `--expect-prompt` to establish that the producer has finished
writing. For an interactive dialogue, use `--template interactive`,
`--expect-prompt`, `--send` (`vigilia` appends a newline), and
an independent final read or exit expectation. Numerical, statistical and sweep
patterns verify the exit status of an independently reviewed comparator or driver;
they do not generate its scientific method. The Docker template assumes an existing
module harness. See the [specification reference](../reference/vigilia-specifications.md)
for advanced native constructs.

Observation is intentionally separate from specification. `--capture --preview`
executes a local shell command once under a ten-second timeout and proposes its
stdout and status. This is not a harness/PTY recording, and does not establish a
requirement. `--output-stdout` previews without writing (JSON change plan). With
explicit expectations, preview does not run the tested command. Correct the product
rather than changing an unchanged requirement. `command-update MODULE COMMAND
--assertion N --expect-exact TEXT` proposes an explicit replacement, and
`command-correct REPORT-DIRECTORY` proposes a correction of an unambiguous single
read assertion in a file-structured module. Both require `--apply` to write.
The repository automation configuration's legacy `test correct do_it` wrapper
now invokes preview-only corrections; review and apply each intended change
explicitly instead of expecting bulk updates.
`vigilia author` prompts for one independent expectation; `--apply` writes.

```bash
vigilia specification-validate vigilia/specifications/basics/summary.yml
vigilia command-edit vigilia/specifications/basics/command_definitions/100_greeting-is-hello.yml
# Execute only after review; use a fresh report directory.
vigilia --module basics/summary.yml --console-type linear --reporting-directory report-basics
```

Validating a file-structured `summary.yml` includes its command definitions;
validating or editing an individual command file checks that file. For a
standalone module, pass its `.module.yml` path to both operations and use that
identity with `--module`.

The validator checks the declarative authoring profile without executing tests,
converters or harnesses. Unknown extension fields are warnings by default and
errors with `--strict`. It is not a complete validator of every legacy or advanced
specification; executable Perl specifications are outside this profile.

## Review and editor integration

The shared planner reports before/after source and directories in JSON. It
preflights expected contents, refuses symlinks and rolls back ordinary write
failures. Serialize writers; multi-file plans are not crash-atomic or locked.
YAML rewrites can change presentation, ordering and comments: review the complete
Git diff. Editors use `WORKFLOW_EDITOR`, `VISUAL`, `EDITOR`, or `vi`; validation
reports issues after editing but does not revert the file. The source configuration
itself is trusted: loading a configured `workflow` project may execute plugin
initialization even when a proposed procedure is not executed.

A YAML-aware editor can associate the versioned [authoring schema](../reference/vigilia-authoring.schema.json)
with selected declarative files. Restrict the patterns to the specification
library if the workspace also contains unrelated summary files. For example,
with the VS Code YAML extension, use workspace settings (adjust the schema path for the checkout):

```json
{"yaml.schemas":{"./docs/reference/vigilia-authoring.schema.json":["**/*.module.yml","**/summary.yml","**/command_definitions/*.yml"]}}
```

This common subset intentionally excludes some advanced native constructs. Use
native validation and the full reference when developing those. Emacs can use a
YAML language server with the same schema; Python and Perl remain native source.
A browser/GUI editor should be evaluated on top of these APIs rather than adding
another source format. No browser frontend is implemented here.

## Optional AI authoring

Use `OPENAI_API_KEY` (`workflow` also supports its existing volatile token store,
which takes precedence when present). Run the commands in the configured project
and library used above, choose an unused operation name and supply an existing
reviewed requirements file.
The shared OpenAI client proposes structured data, and the same offline generators
produce the preview. Neither AI command executes generated knowledge or writes it.
Only explicitly selected files and task metadata are sent to the service; inspect
files and prompts for secrets. `workflow` includes target and role names, not their
configuration values. The client asks the service not to store the response.

```bash
demo-workflow builtin workflow_generate build kernel_ai -- \
    --prompt 'Propose a kernel build procedure' --context README.md
vigilia specification-generate basics --requirements requirements.md \
    --prompt 'Propose an independent greeting assertion'
```

Unresolved requirements are returned instead of a source plan. The model may still
make mistakes; review every command and expectation. To accept, reproduce the
reviewed values using the offline authoring commands or edit the native source.
The supported proposal forms are explicit shell commands and a literal exact read
or exit-code assertion, not arbitrary plugin source. This does not implement AI
patch review, full semantic retrieval, or approval automation. Offline templates
and validation work without an AI account. Use the existing Git and assurance
processes for independent review and evidence after verification.
