# Native `workflow` colour coding: design and requirements

The engine shall retain project-local `conf.<project>-workflow` and
`conf.<project>-configuration` files, without installing them in system grc
directories or requiring grc at runtime, build time or test time. Existing
project discovery is authoritative. Missing files are normal; invalid rules
are diagnosed and skipped. A validation operation reports configuration errors.

The supported presentation-only grammar is `regexp`, `colours` and `count`
(`once` or `more`, default `more` as in grcat), with ordered rules, capture groups, overlapping matches,
comments and separators. Arbitrary code, output modification and shell
execution directives are not supported. Use native Perl regexes, with executable
regex constructs forbidden. Compile once per invocation.

`--color=auto|always|never` and `--no-color` select the policy. Explicit
always/never override nonempty `WORKFLOW_NO_COLOR` and `NO_COLOR`; auto checks
those variables, `TERM=dumb`, and each output descriptor's terminal status.
Regression tests set WORKFLOW_NO_COLOR without changing `vigilia`'s generic
behaviour. Bash completion, exports, structured dumps and internal data are
not presentation surfaces, even when colour is forced.

Apply highlighting only at human-facing output boundaries; do not modify
operation results, capture buffers, exports, logs or assurance evidence.
Removing introduced SGR escapes must recover the original text. Existing
control sequences are passed through. Do not buffer whole running commands.
Keep execution, signals, status, stdin and stream separation intact; where
interception would change terminal or background semantics, bypass it.
Direct system/PTY commands retain their terminal by default; a caller may
explicitly opt in to pipe-safe subprocess presentation for noninteractive,
foreground commands. Previously captured streams can be highlighted at their
presentation boundary. Partial lines must be flushed at EOF; bounded buffering
and prompt/progress handling take priority over matching across flushes.

Keep the parser and renderer in one internal package. Configuration browsers
should reuse that package through engine dispatch, retaining plain legacy
invocation for projects not yet migrated. Detect obsolete installed aliases
without modifying unrelated user or system configuration. Legacy installation
flags are accepted as no-ops during migration. Preserve project-local files
through create, install and rename. Test parser, policy, output invariance,
streaming, discovery, migration, completion and execution with no grc installed.

## Usage

```sh
myproject-workflow --dry-run mytarget build
myproject-workflow --no-color --interactions mytarget build
myproject-workflow --color=always --interactions mytarget build | less -R
WORKFLOW_NO_COLOR=1 myproject-workflow mytarget build
myproject-workflow --color=always --color-subprocess mytarget build
```

Auto colour is independently determined for stdout and stderr. Redirected
stdout (including a pipe or command substitution) is plain by default; a
terminal stderr may still be coloured. Explicit always/never and `--no-color`
use the last supplied policy; `--color=auto` re-enables automatic selection.
The two environment variables are treated as disabling automatic colouring
when defined and nonempty. `--no-color` cannot strip colours emitted by another
application independently of `workflow`.

Engine-generated human-readable help, interaction diagrams, dry-run output,
command annotations and selected diagnostics are presentation boundaries.
Structured YAML help/dumps, completion candidates, exported shell scripts,
recorded captures, logs and evidence are not rewritten. Plugins which emit
raw output directly retain that behaviour. For `system` execution, opt in with
`--color-subprocess` only for pipe-safe foreground commands. Do not use this
option for interactive programs, terminal-sensitive programs, commands that
leave background descendants holding their output descriptors, or evidence
capture. `--color-subprocess` still obeys the selected colour policy. Default
`system`, `use_bash`, `backticks` and `ipc_run_tty` retain their existing direct
execution paths. Existing captured `ipc_open3` and `ipc_run` output can be
highlighted at presentation while preserving the original capture buffers.
The legacy capture modes themselves are not redesigned by this feature.

The pipe-safe mode reads enabled streams concurrently and accumulates complete
lines. An idle partial line is passed through after approximately 150 ms;
progress output and very long lines are also passed through without waiting for
completion. A partial line passed through this way is not subsequently styled.
Existing ANSI escape sequences cause a captured stream to remain unmodified
thereafter. This is intentionally conservative and avoids changing application
styling. A forced terminal style is not a guarantee of matching `grcat`'s exact
escape sequence bytes; the textual content and matching semantics are the
compatibility target.

## Project-local rules

The existing configuration files are read using the project selected by the
engine: `conf.<project>-workflow` for the `workflow` engine and
`conf.<project>-configuration` for the configuration browser. Do not copy or
symlink them into `/usr/share/grc` or register them in `/etc/grc.conf`.
Project creation continues generating both files; they are optional. Missing
or empty files mean no highlighting.

```ini
# Match devices throughout each line.
regexp=/dev/\S*
colours=yellow underline
count=more
-
regexp=ROLE:.*$
colours=magenta bold underline
-
regexp=(host)=(\S+)
colours=default,cyan,green bold
```

Each rule uses `regexp` and `colours` with optional `count` (`more` by default,
or `once`). Separate rules with `-`; blank lines and `#` comments are ignored.
Colours: black, red, green, yellow, blue, magenta, cyan, white, and their
`on_` background variants. Attributes: default/reset/normal, bold, dark,
underline, blink, reverse, concealed; `unchanged` leaves a span alone.
Whitespace combines attributes. Comma-separated styles address the whole match
(index zero) and successive capture groups; unspecified captures inherit the
first style. Later matches and rules override earlier styles on overlapping
characters. Perl regular expressions are supported; Python-only constructs
must be translated. Configuration is trusted project data: executable regex
constructs and other grc directives (e.g. command, concat, skip, replace) are
rejected, but pathological regexes can still be expensive.

```sh
myproject-workflow builtin colour_configuration_validate
myproject-workflow builtin colour_configuration_validate configuration
```

Invalid rules produce diagnostics with the source filename and line number;
normal execution skips them. Validation reports the rule count and fails on
invalid rules even if colour is disabled.

## Configuration browser

New projects and the shipped example browsers delegate their presentation to
the `workflow` engine, retaining the existing browser traversal and YAML output.
The browser output is plain when redirected under auto mode. Explicit colour
forcing is intended only for human consumption, not YAML parsing.

```sh
myproject-configuration --no-color --
myproject-configuration --color=always --
myproject-workflow --color=always builtin configuration_browse -- --
```

Bash completion for `builtin configuration_browse` uses the already loaded
configuration for literal hash paths and offers the standard browser depth
options after the `workflow` argument separator. `builtin colour_configuration_validate`
completes its two valid arguments, `workflow` and `configuration`.

An existing third-party configuration script need not be modified to keep
working. To highlight its browser output without regenerating the configuration,
use the engine's `configuration_browse` builtin as above, or invoke the
compatibility entry point directly:

```sh
workflow --configuration-browser /path/to/myproject-configuration --color=always --
```

The browser runs from the project directory, with its normal arguments and
exit status. Existing direct scripts that have not adopted the delegation
preamble continue to produce their original uncoloured output. To migrate a
custom script's direct invocation, copy the dispatch preamble from the shipped
example configuration or generate a new project and merge that preamble.

## Migration from grc

Install the updated engine, then reinstall a project from its configuration
source directory, bypassing any old shell alias:

```sh
cd /path/to/myproject
workflow builtin configuration_install -- --commands
```

The installer checks `.bashrc` and `.bash_aliases` for the exact old generated
aliases and warns without modifying them. Remove the corresponding lines from
those files or any other startup file where they were installed, then run:

```sh
unalias myproject-workflow myproject-configuration 2>/dev/null || true
```

Restart your shell if necessary. Do not remove unrelated grc configuration.
Optional system-wide cleanup is manual: inspect and remove only the old
project-specific entries in `/etc/grc.conf` and obsolete project-specific
links under `/usr/share/grc` if you no longer use them. The updated engine
never accesses those paths for colour coding. Deprecated `--aliasses`,
`--no-aliasses`, `--grc-configuration` and `--no-grc-configuration` installation
flags remain accepted as no-ops for external scripts.

## Regression validation

```sh
python3 ci/tests/test-workflow-native-colour.py
WORKFLOW_COLOUR_REQUIRE_INTEGRATION=1 python3 ci/tests/test-workflow-native-colour.py
bin/vigilia --module 40_workflow-automator/51_native-colour.module.yml
make check
```

The fixture test checks the seven shipped configuration paths and ignores local
`conf.*` backups or generated files. `--help-options` reports plain YAML values,
not Perl references or executable option callbacks.

The first command exercises the actual internal colour package using core Perl,
and exercises the full CLI if its normal dependencies are available. The
second command and the `vigilia` module require the full CLI integration tests.
The ordinary regression harness sets `WORKFLOW_NO_COLOR=1`, including in test
container images; colour-specific tests explicitly override the setting.
