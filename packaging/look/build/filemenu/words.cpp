#include "words.h"

#include <KLocalizedString>

#include <QLocale>

#include <array>

namespace Tgos
{
struct Language {
    const char *name;
    std::array<const char16_t *, 28> words; // in the order of Word
};

static constexpr Language languages[] = {
    {"en", {u"Open", u"Open File Location", u"Send To", u"Desktop (Create Shortcut)", u"Compressed (Zipped) Folder", u"Bluetooth Device", u"Copy as Path", u"Create Shortcut", u"Paste Shortcut", u"Pin to Start", u"Unpin from Start", u"Refresh", u"View", u"%1 - Shortcut", u"Shortcut created on the desktop", u"Copied to %1", u"Create Desktop Shortcut", u"Uninstall", u"Show Desktop Icons", u"Show Desktop", u"Taskbar Settings", u"Shut Down or Log Out", u"Search", u"Run", u"Pin to Taskbar", u"Unpin from Taskbar", u"End Task", u"%1 can't be ended yet\nIf it stays, restart the PC."}},
    {"cs", {u"Otevřít", u"Otevřít umístění souboru", u"Odeslat", u"Plocha (vytvořit zástupce)", u"Komprimovaná složka (ZIP)", u"Zařízení Bluetooth", u"Kopírovat jako cestu", u"Vytvořit zástupce", u"Vložit zástupce", u"Připnout na start", u"Odepnout ze startu", u"Aktualizovat", u"Zobrazení", u"%1 – zástupce", u"Zástupce byl vytvořen na ploše", u"Zkopírováno do %1", u"Vytvořit zástupce na ploše", u"Odinstalovat", u"Zobrazit ikony na ploše", u"Zobrazit plochu", u"Nastavení hlavního panelu", u"Vypnout nebo se odhlásit", u"Hledat", u"Spustit", u"Připnout na hlavní panel", u"Odepnout z hlavního panelu", u"Ukončit úlohu", u"%1 zatím nelze ukončit\nPokud nezmizí, restartujte počítač."}},
    {"da", {u"Åbn", u"Åbn filplacering", u"Send til", u"Skrivebord (opret genvej)", u"Komprimeret mappe (zip)", u"Bluetooth-enhed", u"Kopiér som sti", u"Opret genvej", u"Indsæt genvej", u"Fastgør til start", u"Frigør fra start", u"Opdater", u"Vis", u"%1 - Genvej", u"Genvejen er oprettet på skrivebordet", u"Kopieret til %1", u"Opret genvej på skrivebordet", u"Fjern", u"Vis skrivebordsikoner", u"Vis skrivebordet", u"Indstillinger for proceslinjen", u"Luk ned eller log ud", u"Søg", u"Kør", u"Fastgør til proceslinjen", u"Frigør fra proceslinjen", u"Afslut opgave", u"%1 kan ikke afsluttes endnu\nGenstart pc'en, hvis det bliver ved."}},
    {"de", {u"Öffnen", u"Dateipfad öffnen", u"Senden an", u"Desktop (Verknüpfung erstellen)", u"ZIP-komprimierter Ordner", u"Bluetooth-Gerät", u"Als Pfad kopieren", u"Verknüpfung erstellen", u"Verknüpfung einfügen", u"An Start anheften", u"Von Start lösen", u"Aktualisieren", u"Ansicht", u"%1 - Verknüpfung", u"Verknüpfung auf dem Desktop erstellt", u"Kopiert nach %1", u"Desktopverknüpfung erstellen", u"Deinstallieren", u"Desktopsymbole anzeigen", u"Desktop anzeigen", u"Taskleisteneinstellungen", u"Herunterfahren oder abmelden", u"Suchen", u"Ausführen", u"An Taskleiste anheften", u"Von Taskleiste lösen", u"Task beenden", u"%1 lässt sich noch nicht beenden\nWenn es so bleibt, den PC neu starten."}},
    {"es", {u"Abrir", u"Abrir ubicación del archivo", u"Enviar a", u"Escritorio (crear acceso directo)", u"Carpeta comprimida (en zip)", u"Dispositivo Bluetooth", u"Copiar como ruta de acceso", u"Crear acceso directo", u"Pegar acceso directo", u"Anclar a Inicio", u"Desanclar de Inicio", u"Actualizar", u"Ver", u"%1 - Acceso directo", u"Acceso directo creado en el escritorio", u"Copiado en %1", u"Crear acceso directo en el escritorio", u"Desinstalar", u"Mostrar iconos del escritorio", u"Mostrar escritorio", u"Configuración de la barra de tareas", u"Apagar o cerrar sesión", u"Buscar", u"Ejecutar", u"Anclar a la barra de tareas", u"Desanclar de la barra de tareas", u"Finalizar tarea", u"%1 aún no se puede finalizar\nSi sigue ahí, reinicie el PC."}},
    {"fi", {u"Avaa", u"Avaa tiedostosijainti", u"Lähetä kohteeseen", u"Työpöytä (luo pikakuvake)", u"Pakattu kansio (ZIP)", u"Bluetooth-laite", u"Kopioi polkuna", u"Luo pikakuvake", u"Liitä pikakuvake", u"Kiinnitä aloitukseen", u"Irrota aloituksesta", u"Päivitä", u"Näytä", u"%1 - Pikakuvake", u"Pikakuvake luotu työpöydälle", u"Kopioitu kohteeseen %1", u"Luo pikakuvake työpöydälle", u"Poista asennus", u"Näytä työpöytäkuvakkeet", u"Näytä työpöytä", u"Tehtäväpalkin asetukset", u"Sammuta tai kirjaudu ulos", u"Haku", u"Suorita", u"Kiinnitä tehtäväpalkkiin", u"Irrota tehtäväpalkista", u"Lopeta tehtävä", u"%1 ei vielä sulkeudu\nJos se jää näkyviin, käynnistä tietokone uudelleen."}},
    {"fr", {u"Ouvrir", u"Ouvrir l'emplacement du fichier", u"Envoyer vers", u"Bureau (créer un raccourci)", u"Dossier compressé (zip)", u"Périphérique Bluetooth", u"Copier en tant que chemin d'accès", u"Créer un raccourci", u"Coller le raccourci", u"Épingler à l'accueil", u"Détacher de l'accueil", u"Actualiser", u"Affichage", u"%1 - Raccourci", u"Raccourci créé sur le bureau", u"Copié dans %1", u"Créer un raccourci sur le bureau", u"Désinstaller", u"Afficher les icônes du bureau", u"Afficher le bureau", u"Paramètres de la barre des tâches", u"Éteindre ou se déconnecter", u"Rechercher", u"Exécuter", u"Épingler à la barre des tâches", u"Détacher de la barre des tâches", u"Fin de tâche", u"Impossible d'arrêter %1 pour l'instant\nSi cela persiste, redémarrez le PC."}},
    {"it", {u"Apri", u"Apri percorso file", u"Invia a", u"Desktop (crea collegamento)", u"Cartella compressa (zip)", u"Dispositivo Bluetooth", u"Copia come percorso", u"Crea collegamento", u"Incolla collegamento", u"Aggiungi a Start", u"Rimuovi da Start", u"Aggiorna", u"Visualizza", u"%1 - Collegamento", u"Collegamento creato sul desktop", u"Copiato in %1", u"Crea collegamento sul desktop", u"Disinstalla", u"Mostra icone del desktop", u"Mostra desktop", u"Impostazioni della barra delle applicazioni", u"Spegni o chiudi sessione", u"Cerca", u"Esegui", u"Aggiungi alla barra delle applicazioni", u"Rimuovi dalla barra delle applicazioni", u"Termina attività", u"Impossibile terminare %1 per ora\nSe resta aperto, riavvia il PC."}},
    {"ja", {u"開く", u"ファイルの場所を開く", u"送る", u"デスクトップ (ショートカットを作成)", u"圧縮 (zip 形式) フォルダー", u"Bluetooth デバイス", u"パスのコピー", u"ショートカットの作成", u"ショートカットの貼り付け", u"スタートにピン留め", u"スタートからピン留めを外す", u"最新の情報に更新", u"表示", u"%1 - ショートカット", u"デスクトップにショートカットを作成しました", u"%1 にコピーしました", u"デスクトップにショートカットを作成", u"アンインストール", u"デスクトップ アイコンの表示", u"デスクトップの表示", u"タスク バーの設定", u"シャットダウンまたはログアウト", u"検索", u"ファイル名を指定して実行", u"タスクバーにピン留め", u"タスクバーからピン留めを外す", u"タスクの終了", u"%1 をまだ終了できません\n続く場合は PC を再起動してください。"}},
    {"ko", {u"열기", u"파일 위치 열기", u"보내기", u"바탕 화면에 바로 가기 만들기", u"압축(ZIP) 폴더", u"Bluetooth 장치", u"경로로 복사", u"바로 가기 만들기", u"바로 가기 붙여넣기", u"시작에 고정", u"시작에서 제거", u"새로 고침", u"보기", u"%1 - 바로 가기", u"바탕 화면에 바로 가기를 만들었습니다", u"복사한 위치: %1", u"바탕 화면에 바로 가기 만들기", u"제거", u"바탕 화면 아이콘 표시", u"바탕 화면 보기", u"작업 표시줄 설정", u"컴퓨터 끄기 또는 로그아웃", u"검색", u"실행", u"작업 표시줄에 고정", u"작업 표시줄에서 제거", u"작업 끝내기", u"%1을(를) 아직 끝낼 수 없습니다\n계속 남아 있으면 PC를 다시 시작하세요."}},
    {"nb", {u"Åpne", u"Åpne filplassering", u"Send til", u"Skrivebord (lag snarvei)", u"Komprimert mappe (zip)", u"Bluetooth-enhet", u"Kopier som bane", u"Lag snarvei", u"Lim inn snarvei", u"Fest til start", u"Løsne fra start", u"Oppdater", u"Vis", u"%1 - Snarvei", u"Snarveien er laget på skrivebordet", u"Kopiert til %1", u"Lag snarvei på skrivebordet", u"Avinstaller", u"Vis skrivebordsikoner", u"Vis skrivebordet", u"Innstillinger for oppgavelinjen", u"Slå av eller logg ut", u"Søk", u"Kjør", u"Fest til oppgavelinjen", u"Løsne fra oppgavelinjen", u"Avslutt oppgave", u"%1 kan ikke avsluttes ennå\nStart PC-en på nytt hvis det vedvarer."}},
    {"nl", {u"Openen", u"Bestandslocatie openen", u"Kopiëren naar", u"Bureaublad (snelkoppeling maken)", u"Gecomprimeerde map (zip)", u"Bluetooth-apparaat", u"Als pad kopiëren", u"Snelkoppeling maken", u"Snelkoppeling plakken", u"Aan Start vastmaken", u"Van Start losmaken", u"Vernieuwen", u"Beeld", u"%1 - Snelkoppeling", u"Snelkoppeling gemaakt op het bureaublad", u"Gekopieerd naar %1", u"Snelkoppeling op bureaublad maken", u"Verwijderen", u"Bureaubladpictogrammen weergeven", u"Bureaublad weergeven", u"Taakbalkinstellingen", u"Afsluiten of afmelden", u"Zoeken", u"Uitvoeren", u"Aan taakbalk vastmaken", u"Van taakbalk losmaken", u"Taak beëindigen", u"%1 kan nog niet worden beëindigd\nStart de pc opnieuw op als dit zo blijft."}},
    {"pl", {u"Otwórz", u"Otwórz lokalizację pliku", u"Wyślij do", u"Pulpit (utwórz skrót)", u"Folder skompresowany (zip)", u"Urządzenie Bluetooth", u"Kopiuj jako ścieżkę", u"Utwórz skrót", u"Wklej skrót", u"Przypnij do menu Start", u"Odepnij od menu Start", u"Odśwież", u"Widok", u"%1 — skrót", u"Utworzono skrót na pulpicie", u"Skopiowano do: %1", u"Utwórz skrót na pulpicie", u"Odinstaluj", u"Pokaż ikony pulpitu", u"Pokaż pulpit", u"Ustawienia paska zadań", u"Wyłącz lub wyloguj się", u"Szukaj", u"Uruchom", u"Przypnij do paska zadań", u"Odepnij od paska zadań", u"Zakończ zadanie", u"Nie można jeszcze zakończyć %1\nJeśli to nie minie, uruchom komputer ponownie."}},
    {"pt", {u"Abrir", u"Abrir localização do ficheiro", u"Enviar para", u"Ambiente de trabalho (criar atalho)", u"Pasta comprimida (zipada)", u"Dispositivo Bluetooth", u"Copiar como caminho", u"Criar atalho", u"Colar atalho", u"Afixar em Iniciar", u"Desafixar de Iniciar", u"Atualizar", u"Ver", u"%1 - Atalho", u"Atalho criado no ambiente de trabalho", u"Copiado para %1", u"Criar atalho no ambiente de trabalho", u"Desinstalar", u"Mostrar ícones do ambiente de trabalho", u"Mostrar ambiente de trabalho", u"Definições da barra de tarefas", u"Desligar ou sair", u"Procurar", u"Executar", u"Afixar na barra de tarefas", u"Desafixar da barra de tarefas", u"Terminar tarefa", u"Ainda não é possível terminar %1\nSe continuar, reinicie o PC."}},
    {"pt_BR", {u"Abrir", u"Abrir local do arquivo", u"Enviar para", u"Área de trabalho (criar atalho)", u"Pasta compactada (zipada)", u"Dispositivo Bluetooth", u"Copiar como caminho", u"Criar atalho", u"Colar atalho", u"Fixar no início", u"Desafixar do início", u"Atualizar", u"Exibir", u"%1 - Atalho", u"Atalho criado na área de trabalho", u"Copiado para %1", u"Criar atalho na área de trabalho", u"Desinstalar", u"Mostrar ícones da área de trabalho", u"Mostrar área de trabalho", u"Configurações da barra de tarefas", u"Desligar ou encerrar sessão", u"Pesquisar", u"Executar", u"Fixar na barra de tarefas", u"Desafixar da barra de tarefas", u"Finalizar tarefa", u"Ainda não é possível finalizar %1\nSe continuar, reinicie o PC."}},
    {"ru", {u"Открыть", u"Расположение файла", u"Отправить", u"Рабочий стол (создать ярлык)", u"Сжатая ZIP-папка", u"Устройство Bluetooth", u"Копировать как путь", u"Создать ярлык", u"Вставить ярлык", u"Закрепить в меню", u"Открепить от меню", u"Обновить", u"Вид", u"%1 - Ярлык", u"Ярлык создан на рабочем столе", u"Скопировано в %1", u"Создать ярлык на рабочем столе", u"Удалить", u"Отображать значки рабочего стола", u"Показать рабочий стол", u"Параметры панели задач", u"Выключение или завершение сеанса", u"Поиск", u"Выполнить", u"Закрепить на панели задач", u"Открепить от панели задач", u"Снять задачу", u"Пока не удаётся завершить %1\nЕсли это не пройдёт, перезагрузите компьютер."}},
    {"sv", {u"Öppna", u"Öppna filens plats", u"Skicka till", u"Skrivbord (skapa genväg)", u"Komprimerad mapp (zip)", u"Bluetooth-enhet", u"Kopiera som sökväg", u"Skapa genväg", u"Klistra in genväg", u"Fäst på start", u"Lossa från start", u"Uppdatera", u"Visa", u"%1 - Genväg", u"Genvägen har skapats på skrivbordet", u"Kopierat till %1", u"Skapa genväg på skrivbordet", u"Avinstallera", u"Visa skrivbordsikoner", u"Visa skrivbordet", u"Inställningar för aktivitetsfältet", u"Stäng av eller logga ut", u"Sök", u"Kör", u"Fäst i aktivitetsfältet", u"Lossa från aktivitetsfältet", u"Avsluta aktivitet", u"%1 kan inte avslutas än\nStarta om datorn om det inte ändras."}},
    {"tr", {u"Aç", u"Dosya konumunu aç", u"Gönder", u"Masaüstü (kısayol oluştur)", u"Sıkıştırılmış klasör (zip)", u"Bluetooth aygıtı", u"Yol olarak kopyala", u"Kısayol oluştur", u"Kısayol yapıştır", u"Başlangıca sabitle", u"Başlangıçtan kaldır", u"Yenile", u"Görünüm", u"%1 - Kısayol", u"Masaüstünde kısayol oluşturuldu", u"%1 konumuna kopyalandı", u"Masaüstü kısayolu oluştur", u"Kaldır", u"Masaüstü simgelerini göster", u"Masaüstünü göster", u"Görev çubuğu ayarları", u"Bilgisayarı veya oturumu kapat", u"Ara", u"Çalıştır", u"Görev çubuğuna sabitle", u"Görev çubuğundan kaldır", u"Görevi sonlandır", u"%1 henüz sonlandırılamıyor\nBöyle kalırsa bilgisayarı yeniden başlatın."}},
    {"uk", {u"Відкрити", u"Розташування файлу", u"Надіслати", u"Робочий стіл (створити ярлик)", u"Стиснута папка (ZIP)", u"Пристрій Bluetooth", u"Копіювати як шлях", u"Створити ярлик", u"Вставити ярлик", u"Закріпити в меню", u"Відкріпити від меню", u"Оновити", u"Вигляд", u"%1 - Ярлик", u"Ярлик створено на робочому столі", u"Скопійовано до %1", u"Створити ярлик на робочому столі", u"Видалити", u"Відображати піктограми робочого столу", u"Показати робочий стіл", u"Параметри панелі завдань", u"Вимкнути або вийти", u"Пошук", u"Виконати", u"Закріпити на панелі завдань", u"Відкріпити від панелі завдань", u"Завершити завдання", u"Поки не вдається завершити %1\nЯкщо це не мине, перезапустіть комп'ютер."}},
    {"zh_CN", {u"打开", u"打开文件所在的位置", u"发送到", u"桌面快捷方式", u"压缩文件夹 (zip)", u"蓝牙设备", u"复制为路径", u"创建快捷方式", u"粘贴快捷方式", u"固定到开始菜单", u"从开始菜单取消固定", u"刷新", u"查看", u"%1 - 快捷方式", u"已在桌面上创建快捷方式", u"已复制到 %1", u"创建桌面快捷方式", u"卸载", u"显示桌面图标", u"显示桌面", u"任务栏设置", u"关机或注销", u"搜索", u"运行", u"固定到任务栏", u"从任务栏取消固定", u"结束任务", u"暂时无法结束 %1\n如果它一直不消失，请重启电脑。"}},
    {"zh_TW", {u"開啟", u"開啟檔案位置", u"傳送到", u"桌面 (建立捷徑)", u"壓縮的資料夾 (zip)", u"藍牙裝置", u"複製為路徑", u"建立捷徑", u"貼上捷徑", u"釘選到開始功能表", u"從開始功能表取消釘選", u"重新整理", u"檢視", u"%1 - 捷徑", u"已在桌面建立捷徑", u"已複製到 %1", u"建立桌面捷徑", u"解除安裝", u"顯示桌面圖示", u"顯示桌面", u"工作列設定", u"關機或登出", u"搜尋", u"執行", u"釘選到工作列", u"從工作列取消釘選", u"結束工作", u"暫時無法結束 %1\n如果它一直沒有消失，請重新啟動電腦。"}},
};

//! nullptr for a language that is not in the list
static const Language *mine()
{
    const QString locale = QLocale().name(), language = locale.section(QLatin1Char('_'), 0, 0);
    const auto has = [](const QString &name) -> const Language * {
        for (const Language &some : languages) {
            if (name == QLatin1String(some.name)) {
                return &some;
            }
        }
        return nullptr;
    };
    if (language == QLatin1String("zh")) {
        const bool old = locale.endsWith(QLatin1String("_TW")) || locale.endsWith(QLatin1String("_HK")) || locale.endsWith(QLatin1String("_MO"));
        return has(old ? QStringLiteral("zh_TW") : QStringLiteral("zh_CN"));
    }
    if (language == QLatin1String("nn") || language == QLatin1String("no")) {
        return has(QStringLiteral("nb"));
    }
    const Language *found = has(locale);
    return found ? found : has(language);
}

//! the few of them that KDE has, for every other language that it speaks
static QString kdes(Word which)
{
    switch (which) {
    case Word::Open:
        return i18nd("kio6", "Open");
    case Word::OpenLocation:
        return i18nd("kio6", "Show target");
    case Word::CopyPath:
        return i18nd("kio6", "Copy Location");
    case Word::Refresh:
        return i18nd("kio6", "Refresh");
    case Word::View:
        return i18nd("kxmlgui6", "&View").remove(QLatin1Char('&'));
    case Word::ShowDesktop:
        return i18nd("plasmashell", "Show Desktop");
    default:
        return QString();
    }
}

QString word(Word which)
{
    static const Language *const own = mine();
    const QString english = QString::fromUtf16(languages[0].words[size_t(which)]);
    if (own) {
        return QString::fromUtf16(own->words[size_t(which)]);
    }
    const QString theirs = kdes(which);
    return theirs.isEmpty() || theirs == QLatin1String("Show target") || theirs == QLatin1String("Copy Location") ? english : theirs;
}
}
