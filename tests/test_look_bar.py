"""Small faults of the bar, the start menu, the status panel, the notices, the clock, the clipboard and the media player that were seen on a running desktop. Each test holds one repair.
There is no Plasma here: a part that is only arithmetic runs in node with stand-ins for what is around it, the others are read."""
import json
import os
import re
import shutil
import subprocess

import pytest

from test_look import LOOK, SHARE, taskbar

FILES = LOOK / "files"
OURS = FILES / "usr/lib64/qt6/qml/org/tgos"
ITEMS = SHARE / "plasma/plasmoids"


def item(name, file):
    return (ITEMS / f"org.kde.plasma.{name}/contents/ui" / file).read_text()


def function(text, name):
    """A function of a QML file as node takes it: without the types of its arguments"""
    head, body = re.search(rf"(?ms)^( *)function {name}\((.*?)\)(?:: \w+)? (\{{[^\n]*\}}|\{{\n.*?^\1\}})$", text).group(2, 3)
    return f"function {name}({re.sub(r':[^,]*', '', head)}) {body}"


def run(program):
    node = shutil.which("node")
    if not node:
        pytest.skip("there is no node to run a part of the file with")
    return json.loads(subprocess.run([node, "-e", f"console.log(JSON.stringify((() => {{ {program} }})()))"], check=True, capture_output=True, text=True).stdout)


def test_two_notices_at_once_do_not_lie_on_each_other_in_the_list():
    """A line got its place while the text of the one above it was not laid out yet, and the motion to that place held it there: two texts and their buttons lay on each other."""
    text = (OURS / "notices/List.qml").read_text()
    assert "add: Transition" not in text and "displaced: Transition" not in text and "remove: Transition" in text
    assert "ListView.onAdd: comes.start()" in text and re.search(r'NumberAnimation \{ id: comes; target: line; property: "opacity";', text)


def test_a_card_is_never_put_over_the_bar():
    """KDE's `Globals` reads the height of the card when it is asked for the places. While the window told of its new height, the card still had the old one: the third long notice lay over the clock."""
    text = item("notifications", "Popup.qml")
    assert text.count("positionPopups()") == 2
    assert re.search(r"readonly property real height: window\.height\n +onHeightChanged: Kde\.Globals\.positionPopups\(\)", text), "asked by the property that KDE reads, not by the window"
    assert re.search(r"onVisibleChanged: if \(visible\) \{ .*Qt\.callLater\(\(\) => Kde\.Globals\.positionPopups\(\)\) \}", text), "KDE shows a new one before it asks"


def test_a_notice_that_waits_for_room_has_the_bell():
    """On a small screen the fourth long notice waits until another one is closed, and nothing said so."""
    counting = function(item("notifications", "Popup.qml"), "count")
    assert run(f"let waits = false; const Store = {{ waiting: 0 }}, seen = []; {counting}; for (const it of [true, true, false, false, true]) {{ count(it); seen.push(Store.waiting) }} return seen") == [1, 1, 0, 0, 1]
    assert "Component.onDestruction: { count(false);" in item("notifications", "Popup.qml") and "unread = open ? 0 : found + waiting;" in (OURS / "notices/Store.qml").read_text()


def test_a_missed_notice_has_the_bell_after_the_clock_was_set_back():
    """The list had been seen at a time that was still to come, and until then no notice was news."""
    program = """
        const Notices = { Notifications: { CreatedRole: "created", UpdatedRole: "updated", IsGroupRole: "group", TypeRole: "type", ReadRole: "read", ExpiredRole: "expired", WasAddedDuringInhibitionRole: "quiet",
            JobType: 1, JobStateRole: "state", DismissedRole: "dismissed", PercentageRole: "percent" } };
        const hour = 3600000, real = Date.now(), running = 0, waiting = 0, open = false; let away, percent, unread;
        const rows = [{ created: new Date(real + 2 * hour - 60000), expired: true }], list = { lastRead: new Date(real + 2 * hour), get count() { return rows.length },
            index: i => i, data: (i, role) => rows[i][role], setData: (i, value, role) => { rows[i][role] = value } };
        %s
        const said = []; count(); said.push(unread);
        rows.unshift({ created: new Date(real), expired: true }); count(); said.push(unread);
        list.lastRead = new Date(real + 1); count(); said.push(unread);
        return said""" % function((OURS / "notices/Store.qml").read_text(), "count")
    assert run(program) == [0, 1, 0]


def test_a_notice_that_slid_away_from_a_resting_pointer_leaves():
    """The pointer rests on the lower of two notices, for example while somebody plays with a gamepad. The upper one leaves, the lower one slides up, and it stayed until the mouse was moved."""
    card = (OURS / "notices/Card.qml").read_text()
    under = re.search(r"readonly property bool under: (.*)", card)[1]
    assert run(f"const at = (y, slid, hovered = true) => {{ const height = 100, over = {{ hovered, point: {{ position: {{ y }} }} }}; return {under} }}; return [at(48, 0), at(48, 122), at(48, 30), at(48, 0, false)]") == [True, False, True, False]
    assert "touched: under ||" in card and "if (card.touched) { card.slid += before - y }" in item("notifications", "Popup.qml")
    moved = re.search(r"onPointChanged: (if \(.*)", card)[1]
    program = "const card = { slid: 122 }, point = { position: { x: 5, y: 48 } }; let wasX = 5, wasY = 48; const said = () => { %s; return card.slid }; const rests = said(); point.position.y = 50; return [rests, said()]" % moved
    assert run(program) == [122, 0], "Qt says that the point changed with each picture, also while the pointer rests"


def test_a_notice_of_a_script_is_in_the_list():
    """KDE leaves out of the list what no known program sent. Missed for a moment, such a notice was gone."""
    assert 'put("etc/xdg/plasmanotifyrc", "Applications][@other", {"ShowInHistory": "true"})' in (LOOK / "install.sh").read_text()


def test_the_switch_shows_when_a_program_holds_the_notices_back():
    """While a program records the screen, the clock had the crossed bell and the switch beside it was off. One press changed nothing that somebody could see."""
    text, panel = item("volume", "main.qml"), item("volume", "Panel.qml")
    on = re.search(r"readonly property bool on: \{ (.*) \}\n", text)[1]
    program = "const now = 1000, says = (inhibited, end) => { const Notifications = { Server: { inhibited } }, notificationsInhibitedUntil = new Date(end); %s }; return [says(true, NaN), says(false, NaN), says(false, 2000), says(false, 500)]" % on
    assert run(program) == [True, False, True, False]
    assert "Notifications.Server.inhibited = false" in function(text.split("id: quiet\n")[1], "set") and "about: board.status.quiet.who" in panel


def test_enter_in_the_start_menu_waits_less_than_a_second():
    """A program that is found by a word of its description opened only when every part of the search had answered, and one that hangs held it for 47 seconds."""
    menu = item("kickoff", "Menu.qml")
    assert re.search(r"Timer \{ id: enough; interval: 750; onTriggered: menu\.openFound\(\) \}", menu) and re.search(r"onCountChanged: \{ .*Qt\.callLater\(menu\.openFound\)", menu)
    program = """
        let entered = "zebra", opened = 0; const search = { text: "zebra" }, moved = false;
        const found = { count: 1, currentIndex: 0, model: null, keep() {} }, enough = { running: true }, open = () => { opened++ };
        const tries = (fits, searching, waits, count, now) => { opened = 0; entered = "zebra"; search.text = now ?? "zebra"; found.count = count; enough.running = waits; %s; openFound(); return opened };
        return [tries(true, true, true, 1), tries(false, true, true, 1), tries(false, true, false, 1), tries(false, true, false, 0), tries(false, false, true, 1), tries(false, true, false, 1, "zebras")]"""
    assert run(program % function(menu, "openFound")) == [1, 0, 1, 0, 1, 0]


def test_a_game_that_ended_at_once_can_be_started_again():
    """For 20 seconds a second press started nothing, and the screen said that the game starts."""
    text = item("kickoff", "main.qml")
    assert int(re.search(r"Timer \{ id: underway; interval: (\d+);", text)[1]) <= 5000
    body = function(text, "openGame")
    assert body.index("return;") < body.index("showText"), "a press that starts nothing says nothing"


def test_paused_music_keeps_its_time():
    """When a player corrected the length of its track, the line went to 0:00 and stayed there: the player's answer was the number from before. The next arrow key jumped to the start."""
    text = item("mediacontroller", "Position.qml")
    assert "onLengthChanged: ask()" in text and "onPlayerChanged: ask()" in text
    program = """
        let now = 60, length = 200, known = true, asked = 0; const told = 60, player = { updatePosition() { asked++ } };
        %s %s
        length = 201; ask(); const longer = now; length = 30; ask(); return [longer, now, asked]""" % (function(text, "held"), function(text, "ask"))
    assert run(program) == [60, 30, 2]


def test_the_panel_closes_with_the_player_that_it_shows():
    """The part of the player was gone before the tray heard of it, and an empty box called "Hidden Icons" stayed."""
    says = re.search(r"function onAppletRemoved\(applet\) \{ if \((.*)\) \{ tray\.close\(\) \} \}", item("systemtray", "main.qml"))[1]
    program = "const closes = (open, current, sheet, applet) => { const tray = { open, current }, board = { sheet }; return Boolean(%s) }; const mine = {}, other = {};" % says
    assert run(program + "return [closes(true, { plasmoid: mine }, {}, mine), closes(true, { plasmoid: mine }, {}, other), closes(true, null, {}, mine), closes(true, null, null, mine), closes(false, null, {}, mine)]") == [
        True, False, True, False, False], "the list of the hidden signs has no sheet, and stays"


def test_the_old_cover_does_not_stay_beside_the_new_song():
    """While a web server did not answer, the picture of the song before stood beside the new title."""
    text = item("mediacontroller", "Cover.qml")
    assert "status === Image.Loading && paintedWidth > 0 && !late" in text and "onSourceChanged: patience.restart()" in text
    assert re.search(r"Timer \{ id: patience; interval: (\d+); onTriggered: picture\.late = picture\.status === Image\.Loading \}", text)[1] == "2000"


def test_a_text_that_somebody_changes_can_be_saved_after_twenty_copies():
    """KDE keeps twenty entries. The page kept KDE's entry itself, which was gone by then: the button to save was gray, and Enter threw the text away."""
    change, board = (OURS / "clipboard/Change.qml").read_text(), (OURS / "clipboard/Board.qml").read_text()
    assert "property var entry" not in change and "old = model.uuid;" in change and 'unsaved: old !== "" && field.text !== before' in change
    program = """
        const Qt = { DisplayRole: "text" }, names = "name", rows = [{ name: "a", text: "one" }, { name: "b", text: "two" }], system = { content: "" }; let stirs, done = [];
        const history = { sourceModel: { rowCount: () => rows.length, index: i => i, data: (i, role) => rows[i][role], setData: (i, text) => { rows[i].text = text } }, moveToTop: name => { done.push(name) }, remove: name => { done.push("-" + name) } };
        %s
        exchange("b", "changed"); const there = [done, rows[1].text, system.content]; done = []; exchange("gone", "written"); return [there, done, system.content]""" % function(board, "exchange")
    assert run(program) == [[["b"], "changed", ""], [], "written"]


def test_the_search_of_the_clipboard_reads_the_beginning_and_leaves_out_what_is_empty():
    """Four texts of 10 MB made the desktop stand still for half a second at each letter. A text that was replaced before KDE had read it is an entry without one, and was an empty line."""
    text = (OURS / "clipboard/Board.qml").read_text()
    assert "filterRowCallback: board.finds(search.asked)" in text
    program = """
        const Qt = { DisplayRole: "text" }, kinds = "kind", readable = decodeURIComponent, long = "x".repeat(5000000);
        const rows = [{ text: "A Word" }, { text: "" }, { text: "", kind: 4 }, { text: "file:///srv/%%C3%%9Cbung" }, { text: "word " + long }, { text: long + " word" }], history = { index: i => i, data: (i, role) => rows[i][role] };
        %s
        const hits = asked => rows.map((_, i) => i).filter(finds(asked)); return [hits(""), hits("word"), hits("\\u00fcb")]"""
    assert run(program % function(text, "finds")) == [[0, 2, 3, 4, 5], [0, 4], [3]]
    assert 'board.empty || search.asked === "" && !board.history.starredOnly' in text, "with nothing but an empty entry, it says that the clipboard is empty"


def test_a_picture_that_was_not_kept_does_not_shimmer():
    """The shimmer means that something is still coming. For a picture that is too large nothing comes, and it went on as long as the list was open."""
    text = (OURS / "clipboard/Entry.qml").read_text()
    assert re.search(r"Skeleton \{[^}]*visible: shot\.status === Image\.Loading \}", text) and "visible: shot.status === Image.Null || shot.status === Image.Error" in text and '"image-missing"' in text


def said(name):
    return "\n".join(new for _, new in taskbar.CHANGES[name])


def test_the_preview_has_room_for_the_buttons_of_the_window_that_plays():
    """The preview was as high as its first window. With the music in the second one, its buttons were cut off."""
    height = re.search(r"Array\.from\(groupToolTipListView.*\|\| toolTipDelegate", said("ToolTipDelegate.qml"))[0]
    program = "const toolTipDelegate = 7, says = (...heights) => { const groupToolTipListView = { contentItem: { children: heights.map(height => ({ height })) } }; return %s }; return [says(195, 233, 195), says(195, 0), says()]" % height
    assert run(program) == [233, 195, 7]


def test_the_preview_asks_again_when_a_player_comes():
    """It asked only for another program. A video that began after the first look had no buttons there until another preview had been open."""
    text = said("ToolTipDelegate.qml")
    assert "function onRowsInserted() { ++toolTipDelegate.players }" in text and "function onRowsRemoved() { ++toolTipDelegate.players }" in text
    assert "playerData: players >= 0 ? mpris2Source.playerForLauncherUrl(launcherUrl, pidParent) : null" in text


def test_a_preview_takes_only_the_name_of_the_program_from_a_title():
    """The last part of a title went, whatever it was: two chapters of a book had the same name, and a song was only its singer."""
    text = (LOOK / "taskbar/ToolTipInstance.qml").read_text()
    names, title = re.search(r"names: (\[.*\])\n", text)[1], re.search(r"(?s)readonly property string title: \{\n(.*?)\n    \}\n", text)[1]
    program = """
        const says = (display, appName, launcherUrl = "") => { const toolTipDelegate = { isWin: true, appName, genericName: "", launcherUrl }; const names = %s; %s; %s };
        return [["Chapter 1 - Draft", "Kate"], ["Chapter 1 - Draft \\u2014 Kate", "Kate"], ["Daft Punk - One More Time", "Haruna"], ["YouTube - Daft Punk \\u2014 Mozilla Firefox", "Firefox"], ["~ : bash \\u2014 Konsole <2>", "Konsole"],
                ["usr \\u2014 Dolphin", "Files", "applications:org.kde.dolphin.desktop"], ["\\u2014 Dolphin", "Dolphin"], ["Untitled", "Kate"], ["\\u65e5\\u8a18 \\u2014 \\u7b46\\u8a18", "\\u7b46\\u8a18"]].map(x => says(...x))""" % (names, function(text, "same"), title)
    assert run(program) == ["Chapter 1 - Draft", "Chapter 1 - Draft", "Daft Punk - One More Time", "YouTube - Daft Punk", "~ : bash <2>", "usr", "Dolphin", "Untitled", "\u65e5\u8a18"]
    assert r"\p{" not in "\n".join(line.split("//")[0] for line in text.splitlines()), "Qt's JavaScript takes it for the letter p, without a word"


def test_a_closed_window_does_not_turn_the_others_gray_in_the_preview():
    """Each picture was looked up by its place in the list. With the first window closed, all others got a new one, and were gray until it came."""
    assert "model?.WinIdList?.[0] ?? toolTipDelegate.windows[index]" in (LOOK / "taskbar/ToolTipInstance.qml").read_text()


def test_a_pinned_program_that_is_gone_says_so():
    """A press on its button did nothing and said nothing."""
    program = """
        const sent = [], DBus = { SessionBus: { asyncCall: call => sent.push(call.arguments[1]) }, string: function (text) { return new String(text) } }, i18nd = (domain, text, name) => text.replace("%%1", name);
        %s
        const says = (IsLauncher, LauncherUrlWithoutIcon, AppName) => misses({ IsLauncher, LauncherUrlWithoutIcon, AppName });
        return [says(true, "applications:org.test.Zebra.desktop", "org.test.Zebra.desktop"), says(true, "applications:steam.desktop", "Steam"), says(true, "preferred://browser", "Firefox"), says(false, "applications:a.desktop", "a.desktop"), sent.map(String)]"""
    assert run(program % function(said("main.qml"), "misses")) == [True, False, False, False, ["Could not find the program 'Zebra'"]]
    assert said("Task.qml").count("tasksRoot.misses(model) || TaskManagerApplet") == 2 and "if (task && !misses(task.model)) {" in said("main.qml"), "a click, Enter, and Meta with a number"
    assert "TaskTools.js" not in taskbar.CHANGES, "KDE's bar takes the one inside its own program, so a change of the file does nothing"


def test_the_emoji_that_enter_takes_has_the_word_in_its_name():
    """"heart" and Enter copied a winking face, which only has the word among its descriptions."""
    hit = function((FILES / "usr/bin/org/kde/plasma/emoji/app/Emojier.qml").read_text(), "hit")
    program = """
        const Qt = { ToolTipRole: 0 }, GridView = {}; let names, asked; const chosen = { index: i => i, data: i => names[i] }, grid = { currentIndex: 0, get count() { return names.length }, positionViewAtIndex() {} };
        %s
        const says = (word, ...all) => { asked = word; names = all; grid.currentIndex = -1; hit(); return names[grid.currentIndex] ?? null };
        return [says("heart", "winking face", "smiling face with hearts", "red heart", "heart with arrow"), says("Dog", "bone", "hot dog", "dog face", "dog"), says("fire", "heart on fire", "fire"), says("sun", "sneezing face", "sunset"), says("love", "kiss"), says("")]"""
    assert run(program % hit) == ["heart with arrow", "dog", "fire", "sunset", "kiss", None]


def test_the_name_of_a_long_month_stands_in_line():
    """September came after August, whose button is narrower: its name wrapped, the button grew to 48 points, and the name stood 6 points lower."""
    assert re.search(r"(?s)\n    Push \{\n        id: \w+\n(?:(?!\n    \}\n).)*?\n        implicitHeight: 36 ", item("digitalclock", "Month.qml"))


def test_the_time_of_another_city_is_right_in_the_night_in_which_the_clocks_change():
    """In Berlin, on the evening before summer time, Tokyo was an hour ahead of itself: its 02:19 is a time that Berlin does not have that night."""
    text = item("digitalclock", "main.qml")
    program = """
        const here = { dateTime: new Date(%%d) }, Locale = {}, Qt = { locale: () => ({ uiLanguages: ["en"], dayName: day => ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][day] }) };
        const moment = tick => tick.getTime(), time = then => [then.getHours(), then.getMinutes()].map(n => String(n).padStart(2, "0")).join(":");
        %s
        return ["+09:00", "-04:00", "+12:45", "-09:30"].map(ahead => there({ timeZoneOffset: "UTC" + ahead, dateTime: here.dateTime }))""" % function(text, "there")
    node = shutil.which("node")
    if not node:
        pytest.skip("there is no node to run a part of the file with")
    says = lambda when: json.loads(subprocess.run([node, "-e", f"console.log(JSON.stringify((() => {{ {program % when} }})()))"], check=True, capture_output=True, text=True, env={**os.environ, "TZ": "Europe/Berlin"}).stdout)
    assert says(1806167940000) == ["02:19 Sun", "13:19", "06:04 Sun", "07:49"]          # 2027-03-27 17:19 UTC
    assert says(1792862340000) == ["02:19 Sun", "13:19", "06:04 Sun", "07:49"]          # 2026-10-24 17:19 UTC


def test_a_hanging_change_of_the_look_leaves_the_switch_alive(tmp_path):
    """The switch waits for its program and starts no second one. One that hung left it without effect until the next sign-in."""
    for name, does in {"kreadconfig6": "exit 0", "kwriteconfig6": "exit 0", "timeout": f'echo "$@" > {tmp_path}/said'}.items():
        (tmp_path / name).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / name).chmod(0o755)
    subprocess.run(["bash", FILES / "usr/libexec/tgos/dark-mode", "on", "Light"], check=True, timeout=30, env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"})
    assert re.fullmatch(r"-k 5 20 plasma-apply-lookandfeel --apply .*\n", (tmp_path / "said").read_text())


def test_half_a_password_does_not_hold_the_panel_open_when_the_network_goes():
    """The line that held it was gone with NetworkManager, and nobody said that nothing is being typed anymore: a press outside no longer closed the panel."""
    text = item("volume", "NetworkPage.qml")
    assert "onTypedChanged: page.panel.status.typing = typed" in text and "Component.onDestruction: if (typed) { page.panel.status.typing = false }" in text


def test_the_end_of_the_volume_stays_where_it_is_while_the_knob_is_held():
    """From above 100 percent down, the end of the line moved from 150 to 100 under the pointer, and the volume jumped from 100 to 65."""
    text = (OURS / "look/Slide.qml").read_text()
    assert "to: isNaN(kept) ? slide.to : kept" in text and "onPressedChanged: { kept = pressed ? to : NaN;" in text


def test_keys_for_a_game_do_not_turn_a_screen_off():
    """The choice of screens takes the keyboard when it opens. Down and Space, pressed for a game, marked its first line and pressed it."""
    text = (FILES / "usr/libexec/org/kde/kscreen/osd/OsdSelector.qml").read_text()
    program = """
        const Qt = new Proxy({}, { get: (_, name) => name }), root = { clicked() {} }; let at, did;
        const timer = () => ({ running: false, restart() { this.running = true } }), fresh = timer(), resting = timer(), lines = [{ click() { did.push("pressed") } }], step = () => { did.push("moved"); at = 0 };
        %s
        const says = (isFresh, ...keys) => { at = -1; did = []; fresh.running = isFresh; resting.running = false; for (const key of keys) { if (key === "rest") { fresh.running = resting.running = false } else { pressed({ key, isAutoRepeat: false }) } } return did };
        return [says(true, "Key_Down", "Key_Space"), says(false, "Key_Down", "Key_Space"), says(false, "Key_Down", "rest", "Key_Space"), says(false, "Key_Down", "Key_Return")]""" % function(text, "pressed")
    assert run(program) == [[], ["moved"], ["moved", "pressed"], ["moved", "pressed"]]
    assert "fresh.restart();" in function(text, "begin") and "Keys.onSpacePressed: event => event.accepted = layouts.still" in (OURS / "screens/Layouts.qml").read_text()


def test_the_word_on_the_main_button_can_be_read_while_it_cannot_be_pressed():
    """"Save" with nothing to save was a pale white word on pale blue, 1.4 to 1 in the light look. The button is as gray as any other then, and fades less than a sign: measured in pictures of the desktop.
    Kirigami gives what can't be used a paler color already."""
    text = (OURS / "look/Push.qml").read_text()
    assert "readonly property bool blue: filled && enabled" in text and "opacity: enabled ? 1 : wordless ? 0.45 : 0.65 " in text
    assert re.search(r"visible: push\.filled \|\| push\.framed; color: push\.blue \? Kirigami\.Theme\.highlightColor : Qt\.alpha\(Kirigami\.Theme\.textColor, 0\.09\)", text)
    assert "color: push.blue ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor" in text
    assert "Kirigami.Theme.textColor: blue ? board.white : board.Kirigami.Theme.textColor" in item("mediacontroller", "Player.qml"), "and the sign on the button that plays"
