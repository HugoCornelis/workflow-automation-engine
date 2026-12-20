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
    libproc-processtable-perl screen unzip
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
when needed). Use a regular user for ordinary tool execution. The default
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

## Optional implementation links

The installed project launcher and configuration locator identify the source
configuration. Current native workflow loading resolves the registered Perl
and Python implementation files there, and shell workflows use the source
`-commands-data` directory. A fresh installation can therefore opt out of
creating individual `-commands*` links in the user bin directory:

```bash
workflow builtin configuration_install -- \
    --commands --no-implementation-links --no-bash-completion
```

For an alternative engine, also specify `--engine-path PATH`. The historical
`--commands` behavior remains the default; `--implementation-links` explicitly
enables it. The opt-out does not delete existing links or change source files.
Repeat `--no-implementation-links` for subsequent installation calls. This
is not an uninstall or cleanup command. Do not remove the project launcher
or configuration locator. Existing scripts that directly address installed
implementation links, or older workflow engine releases, may still need them.
Use a fresh project/home to evaluate the link-free layout first; no manual
cleanup is required. See the [phase 9 investigation](ci-engine-integration-audit.md#phase-9-command-implementation-link-investigation).

## Optional capabilities

- **Bash completion:** Install `bash-completion` if desired. The build supports
  `--disable-bash-completion` and `--with-bash-completion-dir=DIR` on `configure`.
  A project's `configuration_install` can install its completion hook into
  `.bashrc`; inspect that change or source the generated hook explicitly.
- **PDF manuals and AI queries of generated manuals:** Install `pandoc` and
  a LaTeX distribution, for example `texlive-latex-extra`. Existing PDF queries
  do not need to regenerate a manual. AI requests additionally need an API
  credential and access to the configured endpoint.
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
