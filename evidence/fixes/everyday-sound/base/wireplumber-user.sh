# Test harness (E-290): the base's own PipeWire and WirePlumber with made-up sound devices (fake-devices-tail.lua), and which of them become the defaults.
conf=~/.config/wireplumber/wireplumber.conf.d
one() {  # $1 label, $2 TGOS's rule: on or off, $3 devices, $4 (optional) a name to choose by hand
  local a b id
  rm -rf ~/.config ~/.local; mkdir -p $conf ~/.local/share/wireplumber/scripts
  cp /wptest/fake-alsa.lua ~/.local/share/wireplumber/scripts/
  printf 'wireplumber.components = [ { name = fake-alsa.lua, type = script/lua, provides = tgos.fake } ]\nwireplumber.profiles = { main = { tgos.fake = required, pw.node-factory.adapter = required, hardware.audio = disabled, hardware.bluetooth = disabled, hardware.video-capture = disabled } }\ntgos.test = { devices = "%s" }\n' "$3" >$conf/99-test.conf
  [ "$2" = on ] || : >$conf/60-tgos-controller-sound.conf                       # an empty file of the same name is the documented way to turn the rule off
  pipewire >/tmp/pw.log 2>&1 & a=$!; sleep .6; wireplumber >/tmp/wp.log 2>&1 & b=$!; sleep 2.2
  echo "== $1 (TGOS's rule $2; devices: $3)"; grep NODE /tmp/wp.log | sed -E 's/^NODE +/   /; s/ +priority/ priority/'
  if [ -n "$4" ]; then
    id=$(pw-dump | jq -r --arg n "$4" '.[] | select((.info.props["node.name"] // "") | test($n)) | .id' | head -1)
    wpctl set-default "$id"; sleep .8; echo "   chosen by hand: $4"
  fi
  pw-metadata -n default 0 2>/dev/null | sed -nE "s/.*key:'default\.audio\.(sink|source)' value:'\{\"name\":\"([^\"]*)\"\}'.*/   default \1: \2/p"
  if [ -n "$check" ]; then                                                    # the check command of docs/linux-annoyances.md, item 17
    echo "   the documented check command prints:"
    pw-dump | jq -r '.[].info.props? | select(."node.name"? // "" | test("^alsa_.*usb-Sony_.*(Wireless_Controller|DUALSHOCK)") and (endswith(".split") | not)) | "\(."node.name") \(."priority.session")"' | sed 's/^/      /'
  fi
  grep -E "^E |rror" /tmp/wp.log | grep -vE "rtkit" | head -5
  kill $b $a; wait 2>/dev/null
}
one "the complaint" off "board hdmi dualsense"
one "with the rule" on "board hdmi dualsense"
one "the same with the controller's devices as the base's ALSA profile makes them" off "board hdmi dualsense_split"
check=1 one "the same with the controller's devices as the base's ALSA profile makes them" on "board hdmi dualsense_split"
one "that one chosen by hand" on "board dualsense_split" 'alsa_output.usb-Sony.*Speaker__sink$'
check=1 one "what the rule covers, and what it leaves alone" on "edge ds4 ds4dongle inzone headset"
one "only a monitor" off "hdmi_last dualsense"
one "only a monitor" on "hdmi_last dualsense"
one "a headset and the controller" on "board headset dualsense"
one "nothing but the controller" on "dualsense"
one "the controller's speaker chosen by hand" on "board dualsense" alsa_output.usb-Sony
one "the controller's microphone chosen by hand" on "board dualsense" alsa_input.usb-Sony
