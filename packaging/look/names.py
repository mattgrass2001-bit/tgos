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
}
# the line below the name in English, where the program's own says "flatpak". Its translators' words stay
COMMENTS = {"io.github.kolunmi.Bazaar": "Get, update and remove programs"}
# tools for the people who write KDE, and a helper that has no window. They still start by their command
HIDDEN = "org.kde.kdebugsettings", "org.kde.kjournaldbrowser", "org.kde.kmenuedit", "com.gerbilsoft.rom-properties.rp-config", "waydroid-container-restart"
# and one that a PC with one graphics card has no use for. install.sh keeps a visible one, which plasma-workspace/env/tgos-graphics-cards.sh adds on a PC with more
HIDDEN += "cardwire-gui",
# where nobody has translated the program's purpose, and where KDE's words are a whole sentence ("Dienstprogramm für Bildschirmfotos"), as short as the English name
SHORT = {
    "Store": {"cs": "Obchod", "da": "Butik", "de": "Store", "es": "Tienda", "fi": "Kauppa", "fr": "Boutique", "it": "Store", "ja": "ストア", "ko": "스토어", "nb": "Butikk", "nl": "Winkel", "pl": "Sklep", "pt": "Loja", "pt_BR": "Loja",
              "ru": "Магазин", "sv": "Butik", "tr": "Mağaza", "uk": "Крамниця", "zh_CN": "应用商店", "zh_TW": "應用程式商店"},
    "Passwords": {"da": "Adgangskoder", "nb": "Passord", "pt": "Palavras-passe"},
    "Find Files": {"ja": "ファイルを探す", "nb": "Finn filer"},
    "Desktop Sharing": {"ja": "デスクトップの共有", "nb": "Skrivebordsdeling"},
    "Help": {"nb": "Hjelp"},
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
}


def named(text: str, name: str) -> str:
    """The desktop file with NAME for English, and with the words of GenericName for every other language that has some."""
    head, entry, rest = re.match(r"(?s)(.*?\[Desktop Entry\]\n)(.*?)((?:\n\[.*)?)$", text).groups()
    old = re.search(r"(?m)^Name\s*=\s*(.*)$", entry)[1]
    if old == name:
        return text                                             # done before
    own, does = ({lang: said for lang, said in re.findall(rf"(?m)^{key}\[([^\]]+)\]\s*=\s*(.*)$", entry) if not lang.startswith("en")} for key in ("Name", "GenericName"))
    words = {lang: said for lang, said in own.items() if old.lower() not in said.lower() and name != "Desktop Sharing"} | {lang: said.removesuffix(" (VNC)") for lang, said in does.items()} | SHORT.get(name, {})
    lines = [line for line in entry.split("\n") if not re.match(r"(Name|GenericName)(\[[^\]]+\])?\s*=", line)]
    return head + "\n".join([f"Name={name}", *(f"Name[{lang}]={said}" for lang, said in words.items()), f"GenericName={old}", f"X-TGOS-ProgramName={old}", *lines]) + rest


def hidden(text: str) -> str:
    return re.sub(r"(?m)^NoDisplay\s*=.*\n", "", text).replace("[Desktop Entry]\n", "[Desktop Entry]\nNoDisplay=true\n", 1)


def commented(text: str, comment: str) -> str:
    return re.sub(r"(?m)^Comment\s*=.*$", lambda _: f"Comment={comment}", text, count=1)


def main(root: Path) -> None:
    for name, change in [(n, lambda t, n=n: named(t, NAMES[n])) for n in NAMES] + [(n, hidden) for n in HIDDEN] + [(n, lambda t, n=n: commented(t, COMMENTS[n])) for n in COMMENTS]:
        path = root / f"usr/share/applications/{name}.desktop"
        if path.is_file():
            path.write_text(change(path.read_text()))
        else:
            print(f"packaging/look/names.py: this base has no {path.name}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
