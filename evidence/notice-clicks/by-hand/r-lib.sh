. /run/kit/n-lib.sh
kw() { echo "$1" > /tmp/kw$RANDOM.js; script $(ls -t /tmp/kw*.js | head -1); }
mini() { kw "workspace.windowList().filter(w => w.resourceClass == '$1').forEach(w => { w.minimized = true })"; sleep .8; }
front() { kw "workspace.windowList().filter(w => w.resourceClass == '$1' && w.caption.includes('$2')).forEach(w => { workspace.activeWindow = w })"; sleep .8; }
state() { echo "== $1"; kw "workspace.windowList().filter(w => w.normalWindow).forEach(w => print('TGST|' + [w.resourceClass, w.caption, 'active=' + w.active, 'minimized=' + w.minimized, 'wants=' + w.demandsAttention].join('|')))"; grep -a TGST /run/out/kwin.log | tail -n +$((${SEEN:-0} + 1)) | sed 's/^.*TGST|/   /'; SEEN=$(grep -ac TGST /run/out/kwin.log); }
cards() { python3 /run/kit/reader.py | grep "^notification" | cut -d'|' -f2 | paste -sd, | sed "s/^/   cards $1: /"; }
page() { notify-send $3 --hint=string:desktop-entry:org.tgos.Warnings --hint=string:x-tgos-opens:$1 "$2" "Words"; sleep 1.2; }
press() { click ${AT:-1730 45}; sleep ${1:-3}; }
