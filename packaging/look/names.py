#!/usr/bin/python3
"""Gives the system's own programs the name of what they do: python3 names.py DESTDIR   (the image build runs it)

"Files" and not "Dolphin": somebody who opens the start menu for the first time has to find things. Other languages get the words that KDE's translators already
wrote for the same thing (GenericName); where they wrote only a name in their language, it stays (the ones for Krfb only spell it in other letters). The program's own name becomes the line below it,
and search finds both. It also stands in X-TGOS-ProgramName, so that TGOS's notice about a crash can say "Files (Dolphin)" (src/tgos/whyprogram.py). Programs
that people know by name (Steam, Lutris, KDE Connect, whose other half on the phone has the same name) keep it.
"""
import re
import sys
from pathlib import Path

NAMES = {
    "org.kde.dolphin": "Files", "org.kde.konsole": "Terminal", "systemsettings": "Settings", "io.github.kolunmi.Bazaar": "Store", "org.kde.spectacle": "Screenshot", "org.kde.kwrite": "Text Editor",
    "org.kde.kate": "Code Editor", "org.kde.ark": "Archives", "org.kde.filelight": "Disk Usage", "org.kde.kfind": "Find Files", "org.kde.kinfocenter": "About This PC", "org.kde.khelpcenter": "Help",
    "org.kde.kwalletmanager": "Passwords", "org.kde.krdc": "Remote Desktop", "org.kde.krfb": "Desktop Sharing", "org.kde.plasma.emojier": "Emoji", "org.tgos.Dashboard": "Security",
    "cardwire-gui": "Graphics Cards",
    "org.kde.plasma-systemmonitor": "System Monitor",           # KDE's own name. It stands here so that every language of the start menu has one: the menu of the bar shows it too
    "org.kde.koko": "Photos", "org.kde.haruna": "Videos", "org.kde.elisa": "Music", "org.kde.okular": "PDF Viewer", "org.kde.kalk": "Calculator",
}
# parts of the desktop that only ask or say something. They are not in the start menu, and their window has a button in the bar like every other: its picture is a tile too
ASKING = {"org.kde.polkit-kde-authentication-agent-1": ("Permission", "tgos-permission"), "org.kde.ksecretd": ("Passwords", "kwalletmanager"), "org.kde.krdpserver": ("Desktop Sharing", "krfb"),
          "org.freedesktop.impl.portal.desktop.kde": ("TGOS", "tgos-message"), "org.kde.kdialog": ("Message", "tgos-message"), "org.gnome.Zenity": ("Message", "tgos-message")}
# two whose picture has a name that KDE uses for something small as well
PICTURES = {"applications/org.kde.kinfocenter": "org.kde.kinfocenter", "plasma/kinfocenter/externalmodules/kcm_external_plasma-systemmonitor": "speedometer"}
# the line below the name in English, where the program's own says "flatpak". Its translators' words stay
COMMENTS = {"io.github.kolunmi.Bazaar": "Get, update and remove apps"}
# tools for the people who write KDE, and a helper that has no window. They still start by their command
HIDDEN = "org.kde.kdebugsettings", "org.kde.kjournaldbrowser", "org.kde.kmenuedit", "com.gerbilsoft.rom-properties.rp-config", "waydroid-container-restart"
# and one that a PC with one graphics card has no use for. install.sh keeps a visible one, which plasma-workspace/env/tgos-graphics-cards.sh adds on a PC with more
HIDDEN += "cardwire-gui",
# where nobody has translated the program's purpose, and where KDE's words are a whole sentence ("Dienstprogramm für Bildschirmfotos"), as short as the English name
SHORT = {
    "Calculator": {"ja": "電卓", "nb": "Kalkulator"},
    "Store": {"cs": "Obchod", "da": "Butik", "de": "Store", "es": "Tienda", "fi": "Kauppa", "fr": "Boutique", "it": "Store", "ja": "ストア", "ko": "스토어", "nb": "Butikk", "nl": "Winkel", "pl": "Sklep", "pt": "Loja", "pt_BR": "Loja",
              "ru": "Магазин", "sv": "Butik", "tr": "Mağaza", "uk": "Крамниця", "zh_CN": "应用商店", "zh_TW": "應用程式商店"},
    "Passwords": {"da": "Adgangskoder", "nb": "Passord", "pt": "Palavras-passe"},
    "Find Files": {"ja": "ファイルを探す", "nb": "Finn filer"},
    "Desktop Sharing": {"ja": "デスクトップの共有", "nb": "Skrivebordsdeling"},
    "Help": {"nb": "Hjelp"},
    "System Monitor": {"nb": "Systemovervåking"},               # as its window says
    "Graphics Cards": {"cs": "Grafické karty", "da": "Grafikkort", "de": "Grafikkarten", "es": "Tarjetas gráficas", "fi": "Näytönohjaimet", "fr": "Cartes graphiques", "it": "Schede grafiche", "ja": "グラフィックカード", "ko": "그래픽 카드",
                       "nb": "Grafikkort", "nl": "Grafische kaarten", "pl": "Karty graficzne", "pt": "Placas gráficas", "pt_BR": "Placas de vídeo", "ru": "Видеокарты", "sv": "Grafikkort", "tr": "Ekran kartları",
                       "uk": "Відеокарти", "zh_CN": "显卡", "zh_TW": "顯示卡"},
    "Screenshot": {
        "cs": "Snímek obrazovky", "da": "Skærmbillede", "de": "Bildschirmfoto", "es": "Captura de pantalla", "fi": "Kuvakaappaus", "fr": "Capture d'écran", "it": "Schermata", "ja": "スクリーンショット", "ko": "스크린샷",
        "nb": "Skjermbilde", "nl": "Schermafdruk", "pl": "Zrzut ekranu", "pt": "Captura de ecrã", "pt_BR": "Captura de tela", "ru": "Снимок экрана", "sv": "Skärmbild", "tr": "Ekran görüntüsü", "uk": "Знімок екрана",
        "zh_CN": "屏幕截图", "zh_TW": "螢幕擷圖"},
    "Disk Usage": {
        "cs": "Využití disku", "da": "Diskforbrug", "de": "Speicherbelegung", "es": "Uso del disco", "fi": "Levynkäyttö", "fr": "Utilisation du disque", "it": "Uso del disco", "ja": "ディスク使用量", "ko": "디스크 사용량",
        "nb": "Diskbruk", "nl": "Schijfgebruik", "pl": "Użycie dysku", "pt": "Utilização do disco", "pt_BR": "Uso do disco", "ru": "Использование дисков", "sv": "Diskanvändning", "tr": "Disk kullanımı",
        "uk": "Використання диска", "zh_CN": "磁盘使用情况", "zh_TW": "磁碟用量"},
    "Remote Desktop": {
        "cs": "Vzdálená plocha", "da": "Fjernskrivebord", "de": "Remotedesktop", "es": "Escritorio remoto", "fi": "Etätyöpöytä", "fr": "Bureau à distance", "it": "Desktop remoto", "ja": "リモートデスクトップ",
        "ko": "원격 데스크톱", "nb": "Eksternt skrivebord", "nl": "Extern bureaublad", "pl": "Pulpit zdalny", "pt": "Ambiente de trabalho remoto", "pt_BR": "Área de trabalho remota",
        "ru": "Удалённый рабочий стол", "sv": "Fjärrskrivbord", "tr": "Uzak masaüstü", "uk": "Віддалений стіл", "zh_CN": "远程桌面", "zh_TW": "遠端桌面"},
    "Photos": {
        "cs": "Fotky", "da": "Fotos", "de": "Fotos", "es": "Fotos", "fi": "Kuvat", "fr": "Photos", "it": "Foto", "ja": "写真", "ko": "사진", "nb": "Bilder", "nl": "Foto's", "pl": "Zdjęcia", "pt": "Fotografias",
        "pt_BR": "Fotos", "ru": "Фотографии", "sv": "Foton", "tr": "Fotoğraflar", "uk": "Світлини", "zh_CN": "照片", "zh_TW": "相片"},
    "Videos": {
        "cs": "Videa", "da": "Videoer", "de": "Videos", "es": "Vídeos", "fi": "Videot", "fr": "Vidéos", "it": "Video", "ja": "ビデオ", "ko": "동영상", "nb": "Videoer", "nl": "Video's", "pl": "Filmy", "pt": "Vídeos",
        "pt_BR": "Vídeos", "ru": "Видео", "sv": "Videor", "tr": "Videolar", "uk": "Відео", "zh_CN": "视频", "zh_TW": "影片"},
    "Music": {
        "cs": "Hudba", "da": "Musik", "de": "Musik", "es": "Música", "fi": "Musiikki", "fr": "Musique", "it": "Musica", "ja": "ミュージック", "ko": "음악", "nb": "Musikk", "nl": "Muziek", "pl": "Muzyka", "pt": "Música",
        "pt_BR": "Música", "ru": "Музыка", "sv": "Musik", "tr": "Müzik", "uk": "Музика", "zh_CN": "音乐", "zh_TW": "音樂"},
    "PDF Viewer": {
        "cs": "Prohlížeč PDF", "da": "PDF-fremviser", "de": "PDF-Betrachter", "es": "Visor de PDF", "fi": "PDF-katselin", "fr": "Lecteur PDF", "it": "Lettore PDF", "ja": "PDF ビューアー", "ko": "PDF 뷰어",
        "nb": "PDF-leser", "nl": "PDF-lezer", "pl": "Przeglądarka PDF", "pt": "Leitor de PDF", "pt_BR": "Leitor de PDF", "ru": "Просмотр PDF", "sv": "PDF-läsare", "tr": "PDF görüntüleyici", "uk": "Перегляд PDF",
        "zh_CN": "PDF 阅读器", "zh_TW": "PDF 閱讀器"},
}

# what people from Windows type for a program that has another name here. The start menu finds a program by the beginning of each of these words, and asks for every word that was typed
SEARCHED = {"org.kde.plasma-systemmonitor": {
    "en": "Task Manager Taskmanager taskmgr", "cs": "Správce úloh", "da": "Joblisten", "de": "Task-Manager", "es": "Administrador de tareas", "fi": "Tehtävienhallinta", "fr": "Gestionnaire des tâches",
    "it": "Gestione attività", "ja": "タスク マネージャー", "ko": "작업 관리자", "nb": "Oppgavebehandling", "nl": "Taakbeheer", "pl": "Menedżer zadań", "pt": "Gestor de Tarefas", "pt_BR": "Gerenciador de Tarefas",
    "ru": "Диспетчер задач", "sv": "Aktivitetshanteraren", "tr": "Görev Yöneticisi", "uk": "Диспетчер завдань", "zh_CN": "任务管理器", "zh_TW": "工作管理員"}}


def named(text: str, name: str) -> str:
    """The desktop file with NAME for English, and with the words of GenericName for every other language that has some."""
    head, entry, rest = re.match(r"(?s)(.*?\[Desktop Entry\]\n)(.*?)((?:\n\[.*)?)$", text).groups()
    old = re.search(r"(?m)^Name\s*=\s*(.*)$", entry)[1]
    if old == name:                                             # its own name says it already, or this ran before
        more = "".join(f"Name[{lang}]={said}\n" for lang, said in SHORT.get(name, {}).items() if f"\nName[{lang}]=" not in entry)
        return text.replace(f"\nName={name}\n", f"\nName={name}\n{more}", 1)
    own, does = ({lang: said for lang, said in re.findall(rf"(?m)^{key}\[([^\]]+)\]\s*=\s*(.*)$", entry) if not lang.startswith("en")} for key in ("Name", "GenericName"))
    words = {lang: said for lang, said in own.items() if old.lower() not in said.lower() and name != "Desktop Sharing"} | {lang: said.removesuffix(" (VNC)") for lang, said in does.items()} | SHORT.get(name, {})
    lines = [line for line in entry.split("\n") if not re.match(r"(Name|GenericName)(\[[^\]]+\])?\s*=", line)]
    return head + "\n".join([f"Name={name}", *(f"Name[{lang}]={said}" for lang, said in words.items()), f"GenericName={old}", f"X-TGOS-ProgramName={old}", *lines]) + rest


def hidden(text: str) -> str:
    return re.sub(r"(?m)^NoDisplay\s*=.*\n", "", text).replace("[Desktop Entry]\n", "[Desktop Entry]\nNoDisplay=true\n", 1)


def commented(text: str, comment: str) -> str:
    return re.sub(r"(?m)^Comment\s*=.*$", lambda _: f"Comment={comment}", text, count=1)


def pictured(text: str, icon: str) -> str:
    return re.sub(r"(?m)^Icon\s*=.*$", f"Icon={icon}", text, count=1) if re.search(r"(?m)^Icon\s*=", text) else text.replace("[Desktop Entry]\n", f"[Desktop Entry]\nIcon={icon}\n", 1)


def asking(text: str, name: str, icon: str) -> str:
    """Its translators know it as a part of the system ("PolicyKit1-KDE-Legitimationsagent"): other languages get our word, or the English one."""
    return re.sub(r"(?m)^Name\[([^\]]+)\]\s*=.*\n", lambda line: line[0] if line[1] in SHORT.get(name, {}) else "", pictured(named(text, name), icon))


def searched(text: str, words: dict[str, str]) -> str:
    """The words for the search, with WORDS. The English ones go into every language's line, because the search reads only the line of its own language."""
    head, rest = re.match(r"(?s)(.*?\[Desktop Entry\]\n)(.*)$", text).groups()
    known = {lang: said for lang, said in re.findall(r"(?m)^Keywords(?:\[([^\]]+)\])?\s*=\s*(.*)$", rest)}
    lines = ""
    for lang in dict.fromkeys(["", *known, *words]):
        said = [word.strip() for word in known.get(lang, known.get("", "")).split(";")] + f"{words['en']} {words.get(lang, '')}".lower().split()
        if lang != "en":
            lines += f"Keywords{lang and f'[{lang}]'}={';'.join(filter(None, dict.fromkeys(said)))};\n"
    return head + lines + re.sub(r"(?m)^Keywords(\[[^\]]+\])?\s*=.*\n", "", rest)


def main(root: Path) -> None:
    changes = [(f"applications/{n}", lambda t, n=n: named(t, NAMES[n])) for n in NAMES]
    changes += [(f"applications/{n}", lambda t, n=n: asking(t, *ASKING[n])) for n in ASKING]
    changes += [(f"applications/{n}", lambda t, n=n: searched(t, SEARCHED[n])) for n in SEARCHED]
    changes += [(f"applications/{n}", hidden) for n in HIDDEN]
    changes += [(f"applications/{n}", lambda t, n=n: commented(t, COMMENTS[n])) for n in COMMENTS]
    changes += [(n, lambda t, n=n: pictured(t, PICTURES[n])) for n in PICTURES]
    for name, change in changes:
        path = root / f"usr/share/{name}.desktop"
        if path.is_file():
            path.write_text(change(path.read_text()))
        else:
            print(f"packaging/look/names.py: this base has no {path.name}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
