# `workflow` execution and composition

[Technical tutorials](README.md) · [Extension programming](workflow-extension-programming.md)

## Teaser: one procedure, different execution contexts

A role separates an operation from its execution context. For example, a plugin can choose a local development role or a configured remote build role with the same scheduling call:

```python
execute_command_array(commands, {'role': global_roles[role_name]})
```

The engine knows about local processes, SSH, Docker and `tmux` sessions. `--interactions` exposes scheduled operations and roles; `--dry-run` displays literal commands. This is especially valuable before executing a procedure on a different machine. Remote roles have transport-specific semantics; do not assume that a `tmux` submission is a synchronous command with a final exit status.

## 1. Compose a procedure

Run the marked blocks through the [tutorial runner](README.md#run-the-examples). Use the generated local `laptop` role; the other generated role examples are not executed.

<!-- workflow: id=setup tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-compose
workflow builtin configuration_install -- --commands --no-bash-completion --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-compose-workflow builtin target_add build 'Composable procedures' -- --install-commands-python
cat > wv-compose-commands-build.py <<'PY'
def _prepare_commands():
    return ['mkdir -p output', "printf '%s' ready > output/status"]


def build_prepare(argv):
    execute_command_array(_prepare_commands(), {'role': global_roles['laptop']})


def build_prepare_help(command, argv):
    return 'Prepare output in the local role.'


def build_prepare_completor(command, argv, analysis):
    return {}


def build_all(argv):
    commands = _prepare_commands() + ['cat output/status']
    execute_command_array(commands, {'role': global_roles['laptop']})


def build_all_help(command, argv):
    return 'Prepare and inspect the output in the local role.'


def build_all_completor(command, argv, analysis):
    return {}
PY
```
<!-- workflow: end -->

The helper is pure Python: it returns a reusable list of commands. The operations compose that knowledge during scheduling, not by starting a second engine process.

<!-- workflow: id=inspection tags=tutorial,local,ci:smoke,ci:regression -->
```bash
wv-compose-workflow build all --interactions > interactions.txt
grep -F 'mkdir -p output' interactions.txt
wv-compose-workflow build all --dry-run > dry-run.txt
grep -F 'mkdir -p output' dry-run.txt
test ! -e output
wv-compose-workflow build all
test "$(cat output/status)" = ready
```
<!-- workflow: end -->

## 2. Inspect reusable builtin packages

Builtin packages expose domain-specific workflows such as Git, Linux, Buildroot and QEMU. Inspect the available package names and operations before importing any of them into a project target.

<!-- workflow: id=packages tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow --help-builtin-packages-all > packages.txt
grep -F 'Command::Git' packages.txt
workflow Command::Git --help-builtin-package
```
<!-- workflow: end -->

Try `workflow Command::Buildroot --help-builtin-package`, `workflow Command::Linux --help-builtin-package` and `workflow Command::Qemu --help-builtin-package`. The [builtin manual](../../workflow-engine-manual-builtin.rst) describes `workflow_import`, which exposes the selected package under a project target alias. The [import regression examples](../../vigilia/specifications/40_workflow-automator/46_builtin/command_definitions/) illustrate the operation and its removal.

## Export and replay a procedure

After the preceding exercise, the `build all` operation schedules a sequence
of local shell commands. Export that sequence to an explicit filename and
inspect it before replay. The following optional example uses a separate
working directory so the native execution's artifact cannot satisfy the
replay check accidentally.

```bash
wv-compose-workflow build all --export-sh=procedure.sh
bash -n procedure.sh
mkdir replay
(
    cd replay
    ../procedure.sh --dry-run
    test ! -e output
    ../procedure.sh --verbose
    test "$(cat output/status)" = ready
)
```

The generated script does not need the Python plugin or `workflow` at replay
time for this example. More complex workflows can retain external file, tool
and execution-context dependencies. A separate `vigilia` specification can
assert the expected output independently of either execution method. See the
[resolved shell export contract](../design/workflow-shell-export.md) for role
selection, quoting, runtime parameters and limits on semantic equivalence.

## Explore further: execution mechanisms

| Capability | Where to explore |
| --- | --- |
| Roles and SSH/Docker/tmux | Generated `roles.yml`, [feature-testing roles](../../vigilia/specifications/workflow-configurations/feature-testing/feature-testing-configuration-data/roles.yml), `builtin role_add --help` |
| Export a scheduled procedure | [Export and replay](#export-and-replay-a-procedure); [shell export contract](../design/workflow-shell-export.md) |
| Timing and variable export | `--export-times` for native execution; `export_sh_variables` for runtime parameters in generated Bash. See the [shell export contract](../design/workflow-shell-export.md#execution-boundaries-and-migration) and [regression library](../../vigilia/specifications/40_workflow-automator/) |
| Failure policy | `allow_fail`, `allow_fail_silent`, `propagate_exit_code` in command scheduling options; [Python examples](../../vigilia/specifications/workflow-configurations/feature-testing/feature-testing-commands-features-background.py) |
| Dynamic local stage selection | [Local stage lifecycle API](../workflow-local-stage-execution.md), for procedures depending on observed outcomes |

These explorations are optional. Inspect the role and commands before executing on a real host or daemon; no remote operation is needed to complete this tutorial. The local stage API is a Bash runtime, not yet a builtin role-aware scheduler API.
