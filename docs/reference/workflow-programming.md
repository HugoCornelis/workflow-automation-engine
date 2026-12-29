# `workflow` programming reference

[Configuration](workflow-configuration.md) · [Reference index](README.md)

Use the actual extension interface (not direct subprocess calls at load time).
The [extension tutorial](../tutorials/workflow-extension-programming.md)
executes examples of all three supported approaches. The
[feature-testing plugins](../../vigilia/specifications/workflow-configurations/feature-testing/)
and [automation adapters](../../configured-workflows/automation-commands-collections.py)
supply longer examples.

## Operation interface

An operation `build prepare` maps to the function `build_prepare` in a
registered Python/Perl source. For Python, `argv` is the list of arguments.
Help returns text; completion returns a mapping via the completion API.
Example:

```python
import shlex

def build_prepare(argv):
    if len(argv) != 1 or argv[0] not in ('debug', 'release'):
        raise ValueError('Choose debug or release')
    command = 'printf %s ' + shlex.quote(argv[0]) + ' > mode.txt'
    execute_command_array([command], {'propagate_exit_code': 1})

def build_prepare_help(command, argv):
    return 'Prepare a build mode: debug or release.'

def build_prepare_completor(command, argv, analysis):
    return {'debug': 'Debug build', 'release': 'Release build'}
```

For Perl, registered functions are in package Command; use
`execute_shell_command` or `execute_shell_command_array`. The latter expects
an array reference of commands. See the executable tutorial for an exact
Perl example and [the tested Perl extension source](../../vigilia/specifications/workflow-configurations/feature-testing/feature-testing-commands-perl_examples).

A shell-file operation is scheduled as one script invocation. Its filename
and target directory make it discoverable. Comments such as `# help:`,
`# role:` and `# allow_fail:` occur in generated examples, but the
shell-file dispatcher passes the script to the shell rather than interpreting
these comments as help, role or failure-policy declarations. Use an explicit
registered operation/plugin when you need `workflow` scheduling options.
Inspect the source script and its scheduled invocation before execution.

## Scheduling and options

`execute_command_array(commands, options)` schedules Python command strings.
`execute_shell_command_array(\@commands, \%options)` is the corresponding
Perl-style interface. Use one explicit command string for a sequence that must
share a shell, or invoke a separately reviewed script. The engine is not an
argument-vector interpreter for these shell command strings: quote data with
`shlex.quote` or equivalent and validate constrained values before scheduling.

| Option | Role |
| --- | --- |
| `role` | Select execution context; Python examples use `global_roles['laptop']` |
| `allow_fail` | Allow failure where the procedure explicitly permits it |
| `allow_fail_silent` | Allow failure without usual diagnostic |
| `propagate_exit_code` | Preserve a failing child exit status |
| `quiet` | Suppress usual command feedback |
| `dry_run` | Do not execute |
| `literal_dry_run` | For supported adapters, print literal commands in preview |
| `timeout` | Bound command execution as supported by the selected mechanism |
| `sudo` | Prefix execution with sudo (requires reviewed privilege policy) |
| `use_bash` | Invoke Bash for Bash-specific commands |
| `background` | Request background execution |
| `with_stamp` | Create the named operation timestamp mechanism |

Options have context-specific behavior. Do not equate allowing failure to
passing verification. For outcome-dependent serial stages, see the
[local stage execution contract](../workflow-local-stage-execution.md).
Use [execution composition](../tutorials/workflow-execution-and-composition.md)
for role selection and export examples.

## Help and completion

Keep help side-effect free. It should include purpose, synopsis, arguments,
options, prerequisites, exits and output paths; target documentation provides
the surrounding context. Use the engine's `_completor_generic_expander`
with `analysis`, `complete_arguments_array`, `operation_path`,
`option_descriptions` and `positional_arguments`, following the
[document adapter](../../configured-workflows/automation-commands-document-workflows.py).
The completion implementation should never run the product. Native help
and completion are distinct from the operation implementation. Shell files
without registered help handlers do not support individual `--help` and
are not included as operation entries in the native generated manual. A
separate target-matched Perl or Python help handler can document a shell
operation.
Inspect `--help-workflows`, `--interactions` and `--dry-run` before execution.

## Packages and AI

Discover packages with `workflow --help-builtin-packages-all` and
`workflow Command::Git --help-builtin-package`. `builtin workflow_import`
exposes a selected package under a project-local alias. Presence of a help
entry is not a guarantee of implemented package behavior; consult the
actual implementation and tests. Do not use destructive Git or device
operations without a reviewed independent copy.

[AI query and extension design](../workflow-ai-queries-and-builtins.md)
separates implemented PDF query commands from proposals. Keep AI credentials
private; generated source requires review and independent verification.

For Python plugin loading, caching and invalidation details, see [Python Inline cache](../workflow-python-inline-cache.md).
