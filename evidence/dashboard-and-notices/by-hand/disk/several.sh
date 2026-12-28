start 11111111-1111-4111-8111-111111111111; break_var; off; repair_var; reports
eval "$(declare -f mount_disks | sed 's/mount_disks/real_mount/')"; mount_disks() { real_mount; mount -o remount,ro $M/var; }
echo "### /var read-only from the first moment"; start 22222222-2222-4222-8222-222222222222; in_pc cat /run/tgos-crash/allow; off; eval "$(declare -f real_mount | sed 's/real_mount/mount_disks/')"; reports
echo "### and well again"; start 33333333-3333-4333-8333-333333333333; said | tail -3; off; reports
