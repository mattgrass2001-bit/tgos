#!/usr/bin/env bash
# Run a command in a lab VM over SSH (or open a shell). Usage: vm-ssh.sh NAME [command...]
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
NAME="${1:?usage: vm-ssh.sh NAME [command...]}"; shift
load_vm "$NAME"
# shellcheck disable=SC2046
exec ssh $(ssh_opts) "$VM_USER@127.0.0.1" "$@"
