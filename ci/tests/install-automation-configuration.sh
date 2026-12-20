#!/usr/bin/env bash
# Provision disposable configuration sources, then use the native installer.
# Git selects fixture source files, not the installed launcher/link inventory.
set -euo pipefail

work=$(cd -- "${1:?Usage: install-automation-configuration.sh WORK_DIRECTORY}" && pwd -P)
repository=$(git -C "$(dirname -- "$0")" rev-parse --show-toplevel)
if [[ -e "$work/configured-workflows" || -e "$work/home" ]]; then
    echo 'Fixture requires a fresh work directory' >&2
    exit 2
fi

# Copy tracked working-tree sources into a disposable location. This excludes
# developer caches and untracked credentials; configuration loading and
# Inline::Python cache generation must not modify the source checkout.
(
    cd -- "$repository"
    git ls-files -z -- configured-workflows/ |
        tar --null --no-recursion -T - -cf - |
        tar -xf - -C "$work"
)
export HOME="$work/home"
mkdir -p -- "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
(
    cd -- "$work/configured-workflows"
    "$repository/bin/workflow" builtin configuration_install -- \
        --commands --no-implementation-links --engine-path "$repository/bin/workflow" --no-bash-completion
)
# Do not let a missing fixture launcher silently fall back to an installed one.
launcher="$HOME/.local/bin/automation-workflow"
[[ -L "$launcher" && -x "$launcher" &&
   $(readlink -f -- "$launcher") == "$repository/bin/workflow" ]]
[[ -L "$HOME/.local/bin/automation-configuration" &&
   $(readlink -f -- "$HOME/.local/bin/automation-configuration") == "$work/configured-workflows/automation-configuration" ]]
# The native fixture deliberately exercises source-based plugin loading.
shopt -s nullglob
implementation_links=("$HOME/.local/bin/automation-commands"*)
[[ ${#implementation_links[@]} == 0 ]]
