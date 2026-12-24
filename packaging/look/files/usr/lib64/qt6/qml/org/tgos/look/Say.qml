// KDE's catalogs have every text that we borrow, in twenty languages, except these few. check.py looks for them at every build and says when one more is missing.
pragma Singleton
import QtQuick

QtObject {
    readonly property var gaps: ({
        "da": {"Back": "Tilbage", "Close window": "Luk vinduet", "Configure &Bluetooth…": "Konfigurér &Bluetooth…", "Dark Mode": "Mørk tilstand", "Edit Applications…": "Redigér programmer…", "NetworkManager service is not running": "Netværkstjenesten kører ikke",
            "Pair Device…": "Par enhed…", "This will result in higher energy consumption.": "Det bruger mere strøm."},
        "nb": {"Configure &Bluetooth…": "Sett opp &Bluetooth…", "Dark Mode": "Mørk modus", "Input Devices": "Lydinnganger", "NetworkManager service is not running": "Nettverkstjenesten kjører ikke", "Output Devices": "Lydutganger",
            "Pair Device…": "Par enhet…", "This will result in higher energy consumption.": "Det bruker mer strøm."},
        "pt": {"Back": "Voltar", "Brightness": "Brilho", "Clear search": "Limpar a pesquisa", "Configure &Bluetooth…": "Configurar o &Bluetooth…", "Dark Mode": "Modo escuro", "Keyboard Backlight": "Retroiluminação do teclado",
            "NetworkManager service is not running": "O serviço de rede não está a funcionar", "No devices paired": "Sem dispositivos emparelhados", "Pair Device…": "Emparelhar dispositivo…"}
    })
    readonly property var own: gaps[Qt.locale().name.split("_")[0].replace(/^n[no]$/, "nb")] ?? null

    // what KDE says, or our own word where it says it in English
    function it(text: string): string { return own?.[text] ?? text }
}
