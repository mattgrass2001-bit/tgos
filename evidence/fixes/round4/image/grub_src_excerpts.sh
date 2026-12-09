#!/usr/bin/bash
# Source excerpts (GRUB 2.12-83.fc45 = upstream 2.12 + Fedora's grub.patches, prepared by grub_src_prepare.sh) that the
# L3 menuentry guard relies on: what `[ -f FILE ]` does (no file open -> no PCR 9 measurement), how every executed
# command is measured into PCR 8 ("grub_cmd: ..."), how a menuentry definition is turned into a measured command,
# and where file opens get measured (verifiers -> tpm). Also: how the fs drivers walk a path with symlinks
# (ostree's /boot/boot -> . link: the kernel path is (hd0,gptN)/boot/ostree/...).
set -u
G=/srv/tgos-lab/fix4-image/r2/grub-2.12
cd "$G" || exit 1
echo "### GRUB tree: $G ($(git log --oneline | wc -l) commit(s); $(git status --porcelain | wc -l) files changed by the Fedora patches)"
echo; echo "### grub-core/commands/test.c: find_file + get_fileinfo (used by -e/-d/-f)"; sed -n '62,150p' grub-core/commands/test.c
echo; echo "### grub-core/commands/test.c: the -d/-e/-f/-s operators (only -s opens the file)"; sed -n '325,375p' grub-core/commands/test.c
echo; echo "### grub-core/script/execute.c: grub_script_execute_cmdline builds the measured string (argv joined by spaces)"
sed -n '990,1030p' grub-core/script/execute.c
echo; echo "### grub-core/script/execute.c: a block argument is passed (and so measured) as '{' + recorded text + '}'"
grep -n -B2 -A7 'case GRUB_SCRIPT_ARG_TYPE_BLOCK' grub-core/script/execute.c
echo; echo "### grub-core/script/parser.y: menuentry is an ordinary command (grubcmd: word arguments0 block0); its { } block"
echo "### is an argument holding the source text recorded by the lexer between the braces"
sed -n '180,201p;239,253p' grub-core/script/parser.y
echo; echo "### grub-core/commands/tpm.c: commands -> PCR 8 with the 'grub_cmd: ' prefix; files -> PCR 9 (verifier file hook)"
sed -n '36,100p' grub-core/commands/tpm.c
echo; echo "### grub-core/kern/verifiers.c + kern/file.c: file measurement happens in grub_verifiers_open (a grub_file_open filter)"
grep -n 'grub_verifiers_open\|grub_file_filter_register\|verify_string' grub-core/kern/verifiers.c | head
grep -n 'grub_file_filters\|GRUB_FILE_FILTER_VERIFY' grub-core/kern/file.c | head
echo; echo "### grub-core/fs/fshelp.c: the path walk follows symlinks in every component (read_symlink hook, nesting limit 8)"
sed -n '215,252p' grub-core/fs/fshelp.c
