# Native knowledge authoring reference

[Reference index](README.md) · [Executable tutorial](../tutorials/knowledge-authoring.md) · [Authoring guide](../user-guide/knowledge-authoring.md)

These are the current interfaces, not a proposal for a unified option syntax.
Use native help for the installed revision. `workflow` examples below use `P-workflow`
for an installed project launcher; replace `P` with the project name and use
an existing target. For `vigilia`, run from a configured specification library
unless the table says otherwise. Native project loading can execute trusted
initialization code even in a preview.

## Operation matrix

| `workflow` invocation | Default action | Write or execute boundary |
| --- | --- | --- |
| `P-workflow builtin workflow_templates` | List templates (JSON) | No source change |
| `P-workflow builtin workflow_add TARGET OP -- OPTIONS` | Write implementation and registry where needed | `--preview` returns a source plan without writing or executing the procedure |
| `P-workflow builtin workflow_author` | Interactive source proposal | `-- --apply` writes |
| `P-workflow builtin workflow_validate -- SOURCE` | Check sources and print JSON diagnostics | Bash/Python syntax only; `--trusted-perl` permits compile-time code |
| `P-workflow builtin workflow_edit -- SOURCE` | Invoke editor, then validate | Editor writes; no automatic rollback |
| `P-workflow builtin workflow_generate TARGET OP -- --prompt TEXT` | Request AI proposal | External service; no source write or procedure execution |

| `vigilia` invocation | Default action | Write or execute boundary |
| --- | --- | --- |
| `vigilia templates` | List templates (JSON) | No configuration needed |
| `vigilia module-create NAME DESCRIPTION` | Create file-structured module | `--preview` / `--output-json` / `--output-yaml` do not write |
| `vigilia command-add MODULE COMMAND DESCRIPTION` | Add command definition | `--preview` / `--output-stdout` / `--output-yaml` do not write; explicit capture may execute |
| `vigilia author` | Interactive source proposal | `--apply` writes |
| `vigilia command-update MODULE COMMAND` | Propose replacement read assertion | `--apply` writes unless preview requested |
| `vigilia command-correct ERROR-DIRECTORY` | Propose from recorded observed output | `--apply` writes unless preview requested; file-structured only, one unambiguous literal/exact read |
| `vigilia specification-validate SOURCE.yml` | Structural checks, JSON diagnostics | No configuration needed; no test execution |
| `vigilia command-edit SOURCE.yml` | Invoke editor, then validate | No configuration needed; editor writes; no rollback |
| `vigilia specification-generate MODULE --requirements FILE --prompt TEXT` | Request AI proposal | External service; no source write or test execution |

For `workflow_add`, choose one of explicit repeatable `--command`,
`--from-file`, `--from-stdin`, `--bash-history` or `--from-document FILE --workflow-id ID`.
Choose `--py` (default), `--pl`, `--sh` or `--filename` for an existing
registered Python/Perl file. Use `--role` only with Python/Perl;
`--template parameterized` and `--parameter NAME:TYPE:DEFAULT` require Python.
A complete imported Bash procedure is scheduled as one command unless stored
as a native shell file. See [`workflow` configuration](workflow-configuration.md)
and [programming](workflow-programming.md).

For `command-add`, choose one independent read expectation: literal
`--expect-text`, `--expect-exact`, `--expect-regex`, `--expect-from-file`, or
`--expect-file` with `--reference-file`. `--expect-exit-code` can supplement
these or stand alone. `--expect-prompt` / `--send` express interaction;
`--requirement`, `--tag`, `--timeout` record assertion metadata. Exact output
means the entire remaining PTY stream. `--capture --preview` observes local
stdout under a timeout; it is not equivalent to native verification. See
[specification language](vigilia-specifications.md) and the
[authoring schema](vigilia-authoring.schema.json).

## Current option semantics

| Option | Current meaning |
| --- | --- |
| `--preview` | Source proposal without writing; not an execution sandbox |
| `--apply` | Explicitly writes proposals for wizards, command-update and command-correct |
| `--dry-run` | `workflow` execution inspection; distinct from source planning |
| `--output-json` | For `workflow_add` and `command-add`, report the applied plan unless preview is also selected; for `module-create`, preview only; for correction/update, representation with their normal apply boundary |
| `--output-yaml` | Preview a YAML source plan for module-create, command-add and command-update; not supported by every operation |
| `--output-stdout` | Legacy preview alias for command-add and command-correct, not a generic destination selector |
| `--editor` | `workflow` add writes then opens an editor; cannot combine with applied JSON output |
| `--standalone` | Explicit alternate module layout; default is `summary.yml` and `command_definitions/` |
| `--strict` | `vigilia` declarative validation rejects unsupported extension fields; not complete native semantic validation |

The `workflow_add` shell path also prints a plan after applying by default;
Python/Perl normally print registration information unless JSON is requested.
Plans describe paths, before/after content and directories; applying a reviewed
proposal means repeating the explicit authoring operation or editing the
source, not executing arbitrary JSON. Serialize authoring writers; the planner
preflights and rolls back ordinary write failures but is not crash-atomic.

`workflow_edit` and `command-edit` use `WORKFLOW_EDITOR`, `VISUAL`, `EDITOR`
or `vi`; `workflow_add --editor` uses `WORKFLOW_EDITOR` or `vi`. Validation
reports diagnostics after editing; review the Git diff before executing.

AI requests send selected files and metadata to the configured OpenAI service.
Unresolved requirements need human attention; no API response authorizes an
execution or proves product correctness. See [AI-assisted engineering](../tutorials/ai-assisted-engineering.md).
