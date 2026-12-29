# TGOS (KI-492, D-431): GRUB takes one off the count of starts each time its menu comes up (08_fallback_counting). A line for another system, Windows for
# example, puts that one back, so that only starts of TGOS are counted. This is grub-mkconfig_lib's function, which each line below calls, with that step added.
save_default_entry ()
{
  if [ "x${GRUB_SAVEDEFAULT}" = "xtrue" ] ; then
    echo savedefault
  fi
  cat << 'COUNT'
if [ -n "${boot_counter}" -a "${boot_counter}" -ge 0 ]; then
  increment boot_counter
  if [ "${env_block}" ]; then save_env -f "${env_block}" boot_counter; else save_env boot_counter; fi
fi
COUNT
}
