# Test harness (E-291), run inside the unpacked base as an ordinary user with a session bus: the base's WirePlumber reads the two opt-in files of `ujust tgos-tweaks`.
conf=~/.config/wireplumber/wireplumber.conf.d
sink=alsa_output.pci-0000_00_1f.3.analog-stereo
python3 -c 'import wave; w = wave.open("/tmp/h/quiet.wav", "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(bytes(4 * 96000))'      # two seconds of silence
state() { pw-dump | jq -r --arg n $sink '.[] | select((.info.props["node.name"] // "") == $n) | .info.state'; }
case_() {  # $1 on or off
  local a b i
  rm -rf ~/.config ~/.local; mkdir -p $conf ~/.local/share/wireplumber/scripts
  cp /wptest/fake-alsa.lua ~/.local/share/wireplumber/scripts/
  printf 'wireplumber.components = [ { name = fake-alsa.lua, type = script/lua, provides = tgos.fake } ]\nwireplumber.profiles = { main = { tgos.fake = required, pw.node-factory.adapter = required, hardware.audio = disabled, hardware.bluetooth = disabled, hardware.video-capture = disabled } }\ntgos.test = { devices = "board" }\n' >$conf/99-test.conf
  [ "$1" = off ] || for t in bluetooth-headset sound-idle; do /usr/libexec/tgos/tgos-tweak $t on >/dev/null; done
  pipewire >/tmp/pw.log 2>&1 & a=$!; sleep .6; wireplumber >/tmp/wp.log 2>&1 & b=$!; sleep 2
  echo "== the two tweaks $1"
  echo "   bluetooth.autoswitch-to-headset-profile: $(wpctl settings bluetooth.autoswitch-to-headset-profile 2>/dev/null | tr '\n' ' ')"
  echo "   session.suspend-timeout-seconds of $sink: $(pw-dump | jq -r --arg n $sink '.[] | select((.info.props["node.name"] // "") == $n) | .info.props["session.suspend-timeout-seconds"] // "not set"')"
  pw-play /tmp/h/quiet.wav >/tmp/play.log 2>&1 & i=$!
  sleep 1; echo "   while a sound plays: $(state)"; wait $i
  for s in 2 5 3; do sleep $s; n=$((n + s)); echo "   $n s after it ended: $(state)"; done; n=0
  grep -E "^E " /tmp/wp.log | grep -v rtkit | head -5; head -3 /tmp/play.log
  kill $b $a; wait 2>/dev/null
}
case_ off
case_ on
