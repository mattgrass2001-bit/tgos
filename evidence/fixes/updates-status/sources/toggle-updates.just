alias auto-update := toggle-updates

# Turn automatic updates on or off
toggle-updates ACTION="prompt":
    #!/usr/bin/bash
    source /usr/lib/ujust/ujust.sh
    CURRENT_STATE="Disabled"
    if systemctl -q is-enabled uupd.timer; then
      CURRENT_STATE="Enabled"
    elif systemctl -q is-enabled rpm-ostreed-automatic.timer; then
      CURRENT_STATE="Enabled"
    fi
    OPTION={{ ACTION }}
    if [ "$OPTION" == "prompt" ]; then
      echo "Automatic updates are currently: ${bold}${CURRENT_STATE}${normal}"
      echo "Enable or Disable automatic updates?"
      OPTION=$(ugum choose Enable Disable)
    elif [ "$OPTION" == "help" ]; then
      echo "Usage: ujust toggle-updates <option>"
      echo "  <option>: Specify the quick option - 'enable' or 'disable'"
      echo "  Use 'enable' to Enable automatic updates."
      echo "  Use 'disable' to Disable automatic updates."
      exit 0
    fi
    if [ "${OPTION,,}" == "enable" ]; then
      if systemctl is-enabled uupd.timer 2> /dev/null | grep -q not-found; then
        sudo systemctl enable --now flatpak-system-update.timer rpm-ostreed-automatic.timer
        systemctl enable --now --user flatpak-user-update.timer
      else
        sudo systemctl enable uupd.timer
        sudo systemctl disable --now flatpak-system-update.timer rpm-ostreed-automatic.timer
        systemctl disable --now --user flatpak-user-update.timer
      fi
    elif [ "${OPTION,,}" == "disable" ]; then
      if systemctl is-enabled uupd.timer 2> /dev/null | grep -q not-found; then
        sudo systemctl disable --now flatpak-system-update.timer rpm-ostreed-automatic.timer
        systemctl disable --now --user flatpak-user-update.timer
      else
        sudo systemctl disable uupd.timer
      fi
    fi
