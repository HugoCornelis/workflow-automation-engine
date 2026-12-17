#!/bin/sh
# A package operation and the index refresh belong to the same Docker layer.
# Refuse partial index updates; retry transport errors, not arbitrary scripts.
set -eu

export DEBIAN_FRONTEND=noninteractive
operation=${1:?expected install, upgrade, or upgrade-install}
shift
case "$operation" in
    install|upgrade-install) test "$#" -gt 0 ;;
    upgrade) test "$#" -eq 0 ;;
    *) echo "Unsupported APT operation: $operation" >&2; exit 2 ;;
esac

apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
case "$operation" in
    upgrade|upgrade-install) apt-get -o Acquire::Retries=3 upgrade -y ;;
esac
case "$operation" in
    install|upgrade-install) apt-get -o Acquire::Retries=3 install -y "$@" ;;
esac
rm -rf /var/lib/apt/lists/*
