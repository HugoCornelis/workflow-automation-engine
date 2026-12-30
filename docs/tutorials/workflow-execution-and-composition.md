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


def build_equivalence(argv):
    commands = [
        'mkdir -p artifacts',
        'cd artifacts',
        "printf '%s\\n' \"O'Brien\" '' '$HOME' '*.txt' > arguments.txt",
        'cat arguments.txt | tr a-z A-Z > upper.txt',
        'printf "%s" "$(printf computed)" > substitution.txt',
        'printf "%s" diagnostic >&2',
    ]
    execute_command_array(commands, {'role': global_roles['laptop']})


def build_failure(argv):
    # Native system execution can launch a simple command directly. Explicitly
    # invoke Bash for its exit builtin, so both execution modes return 7.
    execute_command_array(['printf before > before.txt', "bash -c 'exit 7'", 'touch after.txt'],
                          {'role': global_roles['laptop'], 'propagate_exit_code': True})


def build_equivalence_help(command, argv):
    return 'Produce literal argument and transformation artifacts.'


def build_equivalence_completor(command, argv, analysis):
    return {}


def build_failure_help(command, argv):
    return 'Stop after a deliberately failing shell operation.'


def build_failure_completor(command, argv, analysis):
    return {}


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

After the preceding exercise, export and replay the same local procedure in
separate directories. The native engine emits command diagnostics which are
not application stdout/stderr; compare the application artifacts, exact
failure status and failure boundary instead. The direct expected values
prevent two identically incorrect implementations from passing.

<!-- workflow: id=export-replay tags=tutorial,local,ci:smoke,ci:regression -->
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
cmp output/status replay/output/status

# A second workflow checks quoting, substitutions, pipelines and cwd state.
wv-compose-workflow build equivalence --export-sh=equivalence.sh
wv-compose-workflow build equivalence
mkdir replay/equivalence
(cd replay/equivalence && ../../equivalence.sh)
diff -r artifacts replay/equivalence/artifacts
printf '%s\n' "O'Brien" '' '$HOME' '*.txt' > expected-arguments.txt
cmp expected-arguments.txt artifacts/arguments.txt
test "$(cat artifacts/substitution.txt)" = computed

# Verify exact exit propagation and the absence of post-failure side effects.
wv-compose-workflow build failure --export-sh=failure.sh
native_status=0
wv-compose-workflow build failure || native_status=$?
mkdir replay/failure
replay_status=0
(cd replay/failure && ../../failure.sh) || replay_status=$?
test "$native_status" -eq 7
test "$replay_status" -eq 7
cmp before.txt replay/failure/before.txt
test ! -e after.txt && test ! -e replay/failure/after.txt
```
<!-- workflow: end -->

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
