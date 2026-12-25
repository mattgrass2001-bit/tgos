// KDE's catalogs have every text that we borrow, in twenty languages, except these few. check.py looks for them at every build and says when one more is missing.
pragma Singleton
import QtQuick

QtObject {
    readonly property var gaps: ({
        "da": {"Back": "Tilbage", "Close window": "Luk vinduet", "Configure &Bluetooth…": "Konfigurér &Bluetooth…", "Dark Mode": "Mørk tilstand", "Edit Applications…": "Redigér programmer…", "NetworkManager service is not running": "Netværkstjenesten kører ikke",
            "Pair Device…": "Par enhed…", "This will result in higher energy consumption.": "Det bruger mere strøm.",
            "Clear Secret Data": "Ryd hemmelige data",
            "The clipboard currently holds a sensitive piece of data that will not be stored in the history.": "Udklipsholderen indeholder følsomme data, som ikke bliver gemt i historikken.",
            "The clipboard currently holds sensitive data": "Udklipsholderen indeholder følsomme data", "Dark": "Mørk", "Light": "Lys", "Medium": "Mellem", "Medium Dark": "Mellemmørk",
            "Medium Light": "Mellemlys", "Neutral": "Neutral", "No recent emojis": "Ingen nylige emojier", "Select Variant": "Vælg variant", "Configure Input Method": "Konfigurér inputmetode",
            "Exit Input Method": "Afslut inputmetode", "Reload Config": "Genindlæs konfiguration"},
        "ja": {"Clear Secret Data": "機密データを消去", "The clipboard currently holds a sensitive piece of data that will not be stored in the history.": "クリップボードには機密データがあります。履歴には保存されません。",
            "The clipboard currently holds sensitive data": "クリップボードに機密データがあります"},
        "nb": {"Configure &Bluetooth…": "Sett opp &Bluetooth…", "Dark Mode": "Mørk modus", "Input Devices": "Lydinnganger", "NetworkManager service is not running": "Nettverkstjenesten kjører ikke", "Output Devices": "Lydutganger",
            "Pair Device…": "Par enhet…", "This will result in higher energy consumption.": "Det bruker mer strøm.",
            "Checking…": "Kontrollerer…", "Repairing…": "Reparerer…", "Clear Secret Data": "Slett hemmelige data",
            "The clipboard currently holds a sensitive piece of data that will not be stored in the history.": "Utklippstavlen inneholder sensitive data som ikke blir lagret i historikken.",
            "The clipboard currently holds sensitive data": "Utklippstavlen inneholder sensitive data"},
        "pt": {"Back": "Voltar", "Brightness": "Brilho", "Clear search": "Limpar a pesquisa", "Configure &Bluetooth…": "Configurar o &Bluetooth…", "Dark Mode": "Modo escuro", "Keyboard Backlight": "Retroiluminação do teclado",
            "NetworkManager service is not running": "O serviço de rede não está a funcionar", "No devices paired": "Sem dispositivos emparelhados", "Pair Device…": "Emparelhar dispositivo…",
            "Creating QR code failed": "Não foi possível criar o código QR", "Edit contents": "Editar o conteúdo", "Invoke action": "Executar a ação", "QR Code": "Código QR",
            "Show QR code": "Mostrar o código QR", "Remove Star": "Remover a estrela", "Star": "Estrela", "Starred Only": "Só com estrela", "Remove from history": "Remover do histórico",
            "Clear Secret Data": "Limpar os dados secretos",
            "The clipboard currently holds a sensitive piece of data that will not be stored in the history.": "A área de transferência contém dados sensíveis que não serão guardados no histórico.",
            "The clipboard currently holds sensitive data": "A área de transferência contém dados sensíveis",
            "An image of the QR code has been copied to clipboard": "A imagem do código QR foi copiada para a área de transferência",
            "Don't unplug yet! Files are still being transferred…": "Não desligue ainda! Ainda estão a ser transferidos ficheiros…", "Checking…": "A verificar…", "Repairing…": "A reparar…",
            "Choose player automatically": "Escolher o leitor automaticamente", "Shuffle": "Ordem aleatória"}
    })
    readonly property var own: gaps[Qt.locale().name.split("_")[0].replace(/^n[no]$/, "nb")] ?? null

    // what KDE says, or our own word where it says it in English
    function it(text: string): string { return own?.[text] ?? text }
}
