# Installation and local validation

[Back to the README](../README.md)

## Ubuntu/Debian prerequisites

The following package list follows the build and runtime dependencies in the
repository's [CI provisioning script](../ci/install-dependencies.sh), with
runner-specific SSH server provisioning separated from normal installation.
Ubuntu 24.04 is used by the hosted CI jobs. Package availability may vary on
older distributions.

```bash
sudo apt update
sudo apt install autoconf automake build-essential git perl \
    python3-dev python3-setuptools python3-wheel python3-yaml python-is-python3 \
    jq libclone-perl libexpect-perl libfile-chdir-perl libfile-find-rule-perl \
    libinline-perl libinline-c-perl libipc-system-simple-perl libjson-perl \
    libnet-ip-perl libterm-readkey-perl libtoml-perl libyaml-pp-perl \
    libwww-perl libxml-parser-perl libtest-deep-perl libtest-number-delta-perl \
    libproc-processtable-perl libparse-recdescent-perl screen unzip
```

From the cloned source tree:

```bash
./autogen.sh
./configure
make
sudo make install
workflow --help
vigilia --help
```

`make install` also installs bundled CPAN modules (including Inline::Python
when needed). Ordinary installation defaults to best-effort CPAN testing:
a failing bundled module test produces a warning but installation continues.
For release verification on a clean environment, require passing tests:

```bash
sudo env CPAN_INSTALL_STRICT_TESTS=1 make install
```

This is the policy used by the CI build/install stage. Already installed
modules may be skipped, and an existing `neurospaces_cpan_modules` build
marker can skip the bundled installation step; strict mode is not a request
to retest an existing installation. Use a fresh configured checkout and
clean runner for dependency verification. Inspect failures rather than
silencing them. Use a regular user for ordinary tool execution. The default
prefix is `/usr/local`; by default the project-launcher installer links to
`/usr/local/bin/workflow`, so the README tutorial assumes that default.
To install a project configuration using an alternative engine, run from its
configuration directory:

```bash
/path/to/workflow builtin configuration_install -- \
    --commands --engine-path /path/to/workflow --no-bash-completion
```

The explicit path must identify an executable file. It replaces an existing
project launcher symlink, but refuses to replace a regular file or directory.
It cannot be combined with `--no-engine`. No system-wide installation is
needed for the launcher, although the engine still requires its dependencies.
The generic GNU build options are described in [INSTALL](../INSTALL).
A shared Git checkout of a project configuration can be installed in the same
way after review; keep machine-specific settings and credentials separate from
the shared source.

## Install the repository automation configuration

Installing the engines does not install every project-specific launcher. To
use the tutorials, demos, CI operations and documentation operations under
`automation-workflow`, run from the source checkout as your normal user:

```bash
(
    cd configured-workflows
    workflow builtin configuration_install -- --commands --no-bash-completion
)
export PATH="$HOME/.local/bin:$HOME/bin:$PATH"
automation-workflow --help-targets
automation-workflow --help-workflows
```

This installs the launcher and source configuration locator, not a copy of the
checkout. Keep the checkout available. If using a non-default engine path,
append `--engine-path "$(command -v workflow)"` to the installation command.
Perform this step after upgrades when the installed engine or source location
changes. See [the demo guide](demos/README.md) and [documentation index](README.md).
The basic `workflow` and `vigilia` examples do not require `automation-workflow`.

## Optional implementation links

The installed project launcher and configuration locator identify the source
configuration. Native `workflow` loading resolves the registered Perl and Python
implementation files there; shell workflows use the source `-commands-data`
directory. By default, configuration installation does not create individual
`-commands*` links in the user bin directory:

```bash
workflow builtin configuration_install -- --commands --no-bash-completion
```

For an alternative engine, also specify `--engine-path PATH`.
`--no-implementation-links` explicitly selects the default; `--implementation-links`
requests the historical layout, for example when external scripts or older
engines depend on these links. The default does not remove existing links or
change source files. Retain the launcher and configuration locator. See the
[phase 9 investigation](ci-engine-integration-audit.md#phase-9-command-implementation-link-investigation).

### Explicit cleanup of legacy implementation links

After upgrading the engine, use the installed project launcher (for example,
`automation-workflow`) to preview legacy links that the current configuration
can identify as its own:

```bash
automation-workflow builtin configuration_implementation_links_cleanup
```

If no older engine or external script needs these links, explicitly remove the
listed candidates:

```bash
automation-workflow builtin configuration_implementation_links_cleanup -- --apply
```

The global dry-run option prints literal, shell-quoted `unlink -- PATH`
commands without executing them, even with `--apply`:

```bash
automation-workflow builtin configuration_implementation_links_cleanup \
    --dry-run -- --apply
```

The printed commands can be copied into a shell, but doing so bypasses the
builtin's final ownership and identity recheck. Prefer the builtin for actual
cleanup.

The operation may also be invoked as `workflow builtin ...` from the project's
source configuration directory. It checks both `~/bin` and `~/.local/bin`,
but only in directories containing a direct configuration-locator symlink to
that project's existing configuration file. A removal candidate must be a
registered implementation filename and a direct symbolic link to its existing
regular source file. The operation rechecks the locator, source, link target
and link identity immediately before unlinking. It never removes the launcher,
configuration locator, source file, ordinary files, directories, foreign links,
chained links, dangling links or unregistered links; redirected bin directories
are not traversed. Stale entries whose source ownership cannot be established
remain for manual review. Cleanup is idempotent and local: it does not export
or remotely schedule deletion commands. Do not run it concurrently with
installation, renaming or other directory modifications; it is not an atomic
transaction and a filesystem error may leave a partially cleaned installation.

To restore the current registered legacy links for compatibility, run from the
source configuration directory:

```bash
workflow builtin configuration_install -- \
    --commands --implementation-links --no-engine --no-bash-completion
```

The launcher and configuration locator remain required for project discovery.

## Optional capabilities

- **Bash completion:** Install `bash-completion` if desired. The build supports
  `--disable-bash-completion` and `--with-bash-completion-dir=DIR` on `configure`.
  A project's `configuration_install` can install its completion hook into
  `.bashrc`; inspect that change or source the generated hook explicitly.
- **PDF manuals and AI queries of generated manuals:** Install `pandoc` and
  a LaTeX distribution, for example `texlive-latex-extra`. Existing PDF queries
  do not need to regenerate a manual. AI requests additionally need an API
  credential and access to the configured endpoint. The default `workflow` viewer
  is Okular; install it if desired or generate without viewing using `--no-view`.
- **Documentation maintenance:** The checked-in portable builtin help reference
  uses Python ReportLab for regeneration and Poppler for PDF checks. Install
  `python3-reportlab poppler-utils` if maintaining that reference. See the
  [documentation release checklist](design/documentation-release-checklist.md).
- **Optional browser integration regressions:** Follow the [Playwright and Chromium setup](vigilia-processing-publication.md#acceptance-checks).
  Basic HTML viewing needs only a browser, not Playwright.
- **Remote and container workflows:** Install the relevant SSH client,
  `sshpass`, `tmux` or Docker tooling only as required by your configurations.
  Docker access is privileged; provision it according to your organization's
  security policy rather than automatically changing group membership.
- **Regression environments:** The runner provisioning script adds
  `openssh-server`, `sshpass`, `tmux`, `libfaketime` and `sudo` to support the
  repository's CI fixtures. It is intended for disposable Ubuntu/Debian runners.

Other distribution package recipes are maintained in the installation-test
Dockerfiles for [Debian](../vigilia/specifications/dockerfiles/Dockerfile.workflow-install-testing-debian),
[Ubuntu](../vigilia/specifications/dockerfiles/Dockerfile.workflow-install-testing-ubuntu),
[Fedora](../vigilia/specifications/dockerfiles/Dockerfile.workflow-install-testing-fedora)
and [openSUSE](../vigilia/specifications/dockerfiles/Dockerfile.workflow-install-testing-opensuse).
These recipes describe test environments, not a promise of compatibility with
all versions of each distribution. Follow the current repository CI results
for the specific revision and environment.

## Verify the installation

Complete the local tutorials in the README first. For repository regression
verification, after configuring, building and installing the matching source
revision, run the shared non-Docker smoke or regression profile as a regular
user from the checkout:

```bash
VIGILIA_TEST_PROFILE=smoke ci/test.sh --test-only
VIGILIA_TEST_PROFILE=regression ci/test.sh --test-only
```

See [the CI guide](../ci/README.md). The unfiltered full suite (including plain
`make check` without CI selectors) includes Docker and other environment-specific
fixtures. Do not execute it against shared infrastructure or a shared Docker
daemon; use a disposable, appropriately provisioned runner.
