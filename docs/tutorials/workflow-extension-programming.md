# `workflow` extension programming

[Technical tutorials](README.md) · [Getting started](../../README.md#getting-started-with-workflow)

## Teaser: a plugin is a discoverable engineering procedure

A few lines of Python turn a shell operation into a named workflow. The engine can inspect its commands, supply help and completions, or execute the same procedure with a configured role. The plugin schedules operations; it should not run them directly with `subprocess.run()` while being loaded or inspected.

```python
def build_prepare(argv):
    execute_command_array(["mkdir -p build", "printf '%s' ready > build/status"])
```

Try the complete version below. The target is `build`, the operation is `prepare`, and the implementation name is `build_prepare`. Use the [tutorial runner](README.md#run-the-examples) to execute the marked blocks together in a fresh environment.

## 1. Create and register an extension

The generated project already contains examples in three languages. Share the
configuration, registry and plugin sources in Git so collaborators can review,
install and extend the same process knowledge. The builtin `target_add` creates a target, a source file and its registry entry; there is no need to maintain command-file symlinks.
The marked exercise teaches hand-written plugins. After creating the target,
you can alternatively preview an additional operation from explicit commands:

```bash
wv-extension-workflow builtin workflow_add build status -- \
    --command 'printf ready' --description 'Report readiness' --preview
```

Remove `--preview` to write the new operation. The optional generator can also
import scripts, saved Bash history and marked document workflows, or generate
a typed parameter parser. See [knowledge authoring](../user-guide/knowledge-authoring.md).

<!-- workflow: id=project tags=tutorial,local,ci:smoke,ci:regression -->
```bash
workflow builtin project_start wv-extension
workflow builtin configuration_install -- --commands --no-bash-completion --engine-path "$(command -v workflow)"
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
wv-extension-workflow builtin target_add build 'Build operations' -- --install-commands-python
wv-extension-workflow builtin workflow_filenames_known full-paths
```
<!-- workflow: end -->

## 2. Implement arguments, help and completion in Python

The `argv` parameter is a list of operation arguments. Validate it and quote any data interpolated into shell commands. `_help` returns descriptive text; `_completor` returns a completion mapping. More complex completors can use `_completor_generic_expander` as in the repository's [document adapter](../../configured-workflows/automation-commands-document-workflows.py).

<!-- workflow: id=python-plugin tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cat > wv-extension-commands-build.py <<'PY'
import shlex


def build_prepare(argv):
    mode = argv[0] if argv else 'debug'
    if len(argv) > 1 or mode not in ('debug', 'release'):
        raise ValueError('expected debug or release')
    execute_command_array([
        'mkdir -p build',
        "printf '%s' " + shlex.quote(mode) + ' > build/status',
    ])


def build_prepare_help(command, argv):
    return 'Prepare a build directory (debug or release).'


def build_prepare_completor(command, argv, analysis):
    return {'debug': 'Debug build', 'release': 'Release build'}
PY
wv-extension-workflow --help-workflows > operations.txt
grep -F 'build prepare' operations.txt
wv-extension-workflow build prepare --help > help.txt
grep -F 'Prepare a build directory' help.txt
wv-extension-workflow build prepare release --dry-run
wv-extension-workflow build prepare release --interactions
test ! -e build
wv-extension-workflow build prepare release
test "$(cat build/status)" = release
```
<!-- workflow: end -->

In an interactive shell with the project's Bash completion configured, try `wv-extension-workflow build prepare ` followed by Tab. To inspect completion without modifying `.bashrc`, the engine also exposes `--bash-completion`:

<!-- workflow: id=completion tags=tutorial,local,ci:smoke,ci:regression -->
```bash
line='wv-extension-workflow build prepare r'
wv-extension-workflow --bash-completion "$line" 3 "${#line}" > completions.txt
grep -F 'release' completions.txt
```
<!-- workflow: end -->

## 3. Implement a Perl operation and a shell operation

A Perl plugin defines functions in package `Command`; the operation receives an array reference. Shell operations live in the target directory under `-commands-data` and may contain a `# help:` source comment. Unlike a registered help function, that comment is not selected by native `--help` or the manual generator. All three forms expose operations through the same command-line interface.

<!-- workflow: id=perl-and-shell tags=tutorial,local,ci:smoke,ci:regression -->
```bash
cat > wv-extension-commands-perl_examples <<'PERL'
package Command;
sub perl_examples_status {
    execute_shell_command('cat build/status');
}
sub perl_examples_status_help {
    return 'Read the configured build mode.';
}
sub perl_examples_status_completor { return {}; }
1;
PERL
cat > wv-extension-commands-data/examples_sh/sh_single_command.sh <<'SH'
#!/bin/sh
printf '%s' 'shell operation' > build/shell.txt
# help: Produce a shell-generated artifact.
SH
wv-extension-workflow perl_examples status --help
wv-extension-workflow perl_examples status > status.txt
grep -F release status.txt
wv-extension-workflow examples_sh sh_single_command
test "$(cat build/shell.txt)" = 'shell operation'
```
<!-- workflow: end -->

## Explore further

The source registry is `wv-extension-configuration-data/workflow_filenames.yml`. Inspect the generated configuration, add an operation to one of the files, and see it appear in `--help-workflows` without reinstalling command links. The builtin `lint` checks workflow declarations; `manual` generates documentation from help functions and interactions. These optional commands illustrate the next step (PDF generation has extra dependencies):

```bash
wv-extension-workflow builtin lint
wv-extension-workflow builtin manual build -- --output-pdf
```

Continue with [execution and composition](workflow-execution-and-composition.md). For the API surface, see the [generated-style feature-testing plugins](../../vigilia/specifications/workflow-configurations/feature-testing/) and [builtin manual](../../workflow-engine-manual-builtin.rst).
