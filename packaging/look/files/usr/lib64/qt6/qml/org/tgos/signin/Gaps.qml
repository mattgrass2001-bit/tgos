// The words of KDE that these pages use and that KDE does not have in one of our languages: KDE gives them in English, and this table knows them by it (the same way as Say.qml)
pragma Singleton
import QtQuick

QtObject {
    readonly property var gaps: ({
        "da": {"&Cancel": "Annullér", "&Hibernate": "Dvale", "&Log Out": "Log ud", "&Log Out Now": "Log ud nu", "&Restart": "Genstart", "&Restart Now": "Genstart nu",
            "&Shut Down": "Luk ned", "&Shut Down Now": "Luk ned nu", "Slee&p": "Slumre", "Hide Password": "Skjul adgangskode", "Show Password": "Vis adgangskode",
            "Install Updates and Restart": "Installér opdateringer og genstart", "Install Updates and Shut Down": "Installér opdateringer og luk ned",
            "Show On-Screen Keyboard": "Vis skærmtastatur", "Switch layout": "Skift tastaturlayout", "Restarting in 1 second": "Genstarter om 1 sekund",
            "Restarting in %1 seconds": "Genstarter om %1 sekunder", "Shutting down in 1 second": "Lukker ned om 1 sekund",
            "Shutting down in %1 seconds": "Lukker ned om %1 sekunder", "Logging out in 1 second": "Logger ud om 1 sekund", "Logging out in %1 seconds": "Logger ud om %1 sekunder",
            "Installing software updates and restarting in 1 second": "Installerer opdateringer og genstarter om 1 sekund",
            "Installing software updates and restarting in %1 seconds": "Installerer opdateringer og genstarter om %1 sekunder",
            "Installing software updates and shutting down in 1 second": "Installerer opdateringer og lukker ned om 1 sekund",
            "Installing software updates and shutting down in %1 seconds": "Installerer opdateringer og lukker ned om %1 sekunder",
            "One other user is currently logged in. If the computer is shut down or restarted, that user may lose work.": "En anden bruger er logget ind. Hvis computeren lukkes ned eller genstartes, kan denne bruger miste sit arbejde.",
            "%1 other users are currently logged in. If the computer is shut down or restarted, those users may lose work.": "%1 andre brugere er logget ind. Hvis computeren lukkes ned eller genstartes, kan de miste deres arbejde.",
            "When restarted, the computer will enter UEFI firmware settings.": "Ved genstart åbner computeren UEFI-firmwareindstillingerne.",
            "When restarted, the computer will enter the firmware setup screen.": "Ved genstart åbner computeren firmwareopsætningen.",
            "When restarted, the computer will enter the boot loader menu.": "Ved genstart viser computeren opstartsmenuen.",
            "When restarted, the computer will switch to %1.": "Ved genstart skifter computeren til %1.",
            "(or scan your fingerprint on the reader)": "(eller scan dit fingeraftryk på læseren)"},
        "ja": {"Installing software updates and shutting down in 1 second": "更新をインストールして 1 秒後にシャットダウンします",
            "Installing software updates and shutting down in %1 seconds": "更新をインストールして %1 秒後にシャットダウンします"},
        "nb": {"&Cancel": "Avbryt", "&Hibernate": "Dvalemodus", "&Log Out": "Logg ut", "&Log Out Now": "Logg ut nå", "&Restart": "Start på nytt", "&Restart Now": "Start på nytt nå",
            "&Shut Down": "Slå av", "&Shut Down Now": "Slå av nå", "Slee&p": "Hvilemodus", "Hide Password": "Skjul passord", "Show Password": "Vis passord",
            "Install Updates and Restart": "Installer oppdateringer og start på nytt", "Install Updates and Shut Down": "Installer oppdateringer og slå av",
            "Show On-Screen Keyboard": "Vis skjermtastatur", "Switch layout": "Bytt tastaturoppsett", "Restarting in 1 second": "Starter på nytt om 1 sekund",
            "Restarting in %1 seconds": "Starter på nytt om %1 sekunder", "Shutting down in 1 second": "Slår av om 1 sekund",
            "Shutting down in %1 seconds": "Slår av om %1 sekunder", "Logging out in 1 second": "Logger ut om 1 sekund", "Logging out in %1 seconds": "Logger ut om %1 sekunder",
            "Installing software updates and restarting in 1 second": "Installerer oppdateringer og starter på nytt om 1 sekund",
            "Installing software updates and restarting in %1 seconds": "Installerer oppdateringer og starter på nytt om %1 sekunder",
            "Installing software updates and shutting down in 1 second": "Installerer oppdateringer og slår av om 1 sekund",
            "Installing software updates and shutting down in %1 seconds": "Installerer oppdateringer og slår av om %1 sekunder",
            "One other user is currently logged in. If the computer is shut down or restarted, that user may lose work.": "Én annen bruker er logget inn. Hvis datamaskinen slås av eller startes på nytt, kan denne brukeren miste arbeid.",
            "%1 other users are currently logged in. If the computer is shut down or restarted, those users may lose work.": "%1 andre brukere er logget inn. Hvis datamaskinen slås av eller startes på nytt, kan de miste arbeid.",
            "When restarted, the computer will enter UEFI firmware settings.": "Ved omstart åpner datamaskinen UEFI-innstillingene.",
            "When restarted, the computer will enter the firmware setup screen.": "Ved omstart åpner datamaskinen fastvareoppsettet.",
            "When restarted, the computer will enter the boot loader menu.": "Ved omstart viser datamaskinen oppstartsmenyen.",
            "When restarted, the computer will switch to %1.": "Ved omstart bytter datamaskinen til %1."},
        "pt": {"&Cancel": "Cancelar", "&Hibernate": "Hibernar", "&Log Out": "Terminar a sessão", "&Log Out Now": "Terminar a sessão agora", "&Restart": "Reiniciar",
            "&Restart Now": "Reiniciar agora", "&Shut Down": "Desligar", "&Shut Down Now": "Desligar agora", "Slee&p": "Suspender", "Hide Password": "Ocultar a palavra-passe",
            "Show Password": "Mostrar a palavra-passe", "Install Updates and Restart": "Instalar atualizações e reiniciar",
            "Install Updates and Shut Down": "Instalar atualizações e desligar", "Show On-Screen Keyboard": "Mostrar o teclado no ecrã",
            "Switch layout": "Mudar a disposição do teclado", "Restarting in 1 second": "A reiniciar dentro de 1 segundo",
            "Restarting in %1 seconds": "A reiniciar dentro de %1 segundos", "Shutting down in 1 second": "A desligar dentro de 1 segundo",
            "Shutting down in %1 seconds": "A desligar dentro de %1 segundos", "Logging out in 1 second": "A terminar a sessão dentro de 1 segundo",
            "Logging out in %1 seconds": "A terminar a sessão dentro de %1 segundos",
            "Installing software updates and restarting in 1 second": "A instalar atualizações e a reiniciar dentro de 1 segundo",
            "Installing software updates and restarting in %1 seconds": "A instalar atualizações e a reiniciar dentro de %1 segundos",
            "Installing software updates and shutting down in 1 second": "A instalar atualizações e a desligar dentro de 1 segundo",
            "Installing software updates and shutting down in %1 seconds": "A instalar atualizações e a desligar dentro de %1 segundos",
            "One other user is currently logged in. If the computer is shut down or restarted, that user may lose work.": "Há outro utilizador com sessão iniciada. Se o computador for desligado ou reiniciado, esse utilizador pode perder trabalho.",
            "%1 other users are currently logged in. If the computer is shut down or restarted, those users may lose work.": "Há %1 outros utilizadores com sessão iniciada. Se o computador for desligado ou reiniciado, esses utilizadores podem perder trabalho.",
            "When restarted, the computer will enter UEFI firmware settings.": "Ao reiniciar, o computador abre as definições do firmware UEFI.",
            "When restarted, the computer will enter the firmware setup screen.": "Ao reiniciar, o computador abre a configuração do firmware.",
            "When restarted, the computer will enter the boot loader menu.": "Ao reiniciar, o computador abre o menu de arranque.",
            "When restarted, the computer will switch to %1.": "Ao reiniciar, o computador muda para %1.", "Login Failed": "A sessão não foi iniciada",
            "Caps Lock is on": "O Caps Lock está ligado", "Log In": "Iniciar sessão", "Password": "Palavra-passe", "Username": "Nome de utilizador", "Restart": "Reiniciar",
            "Shut Down": "Desligar", "Other…": "Outro…", "Sleep": "Suspender", "Hibernate": "Hibernar"},
        "tr": {"Hide Password": "Parolayı gizle", "Show Password": "Parolayı göster", "Show On-Screen Keyboard": "Ekran klavyesini göster"}
    })
    readonly property var own: gaps[Qt.locale().name.split("_")[0].replace(/^n[no]$/, "nb")] ?? null

    // `value` is what stands in the text for %1
    function it(text: string, value: var): string {
        return own?.[text] ?? (value === undefined ? text : own?.[text.replace(String(value), "%1")]?.replace("%1", String(value)) ?? text)
    }
    // KDE has some of its words in one of its programs and not in the other
    function other(text: string, english: string, also: string): string { return text === english ? also : text }
    // for a button: without the letter that KDE underlines, "&Restart", or "再起動(&R)" where the words have no such letter
    function word(text: string): string { return it(text, undefined).replace(/\s*\(&.\)/, "").replace("&", "") }
}
