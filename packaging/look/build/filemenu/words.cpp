#include "words.h"

#include <QLocale>

#include <array>

namespace Tgos
{
struct Language {
    const char *name;
    std::array<const char16_t *, 16> words; // in the order of Word
};

static constexpr Language languages[] = {
    {"en", {u"Open", u"Open File Location", u"Send To", u"Desktop (Create Shortcut)", u"Compressed (Zipped) Folder", u"Bluetooth Device", u"Copy as Path", u"Create Shortcut", u"Paste Shortcut", u"Pin to Start", u"Unpin from Start", u"Refresh", u"View", u"%1 - Shortcut", u"Shortcut created on the desktop", u"Copied to %1"}},
    {"cs", {u"Otevřít", u"Otevřít umístění souboru", u"Odeslat", u"Plocha (vytvořit zástupce)", u"Komprimovaná složka (ZIP)", u"Zařízení Bluetooth", u"Kopírovat jako cestu", u"Vytvořit zástupce", u"Vložit zástupce", u"Připnout na start", u"Odepnout ze startu", u"Aktualizovat", u"Zobrazení", u"%1 – zástupce", u"Zástupce byl vytvořen na ploše", u"Zkopírováno do %1"}},
    {"da", {u"Åbn", u"Åbn filplacering", u"Send til", u"Skrivebord (opret genvej)", u"Komprimeret mappe (zip)", u"Bluetooth-enhed", u"Kopiér som sti", u"Opret genvej", u"Indsæt genvej", u"Fastgør til start", u"Frigør fra start", u"Opdater", u"Vis", u"%1 - Genvej", u"Genvejen er oprettet på skrivebordet", u"Kopieret til %1"}},
    {"de", {u"Öffnen", u"Dateipfad öffnen", u"Senden an", u"Desktop (Verknüpfung erstellen)", u"ZIP-komprimierter Ordner", u"Bluetooth-Gerät", u"Als Pfad kopieren", u"Verknüpfung erstellen", u"Verknüpfung einfügen", u"An Start anheften", u"Von Start lösen", u"Aktualisieren", u"Ansicht", u"%1 - Verknüpfung", u"Verknüpfung auf dem Desktop erstellt", u"Kopiert nach %1"}},
    {"es", {u"Abrir", u"Abrir ubicación del archivo", u"Enviar a", u"Escritorio (crear acceso directo)", u"Carpeta comprimida (en zip)", u"Dispositivo Bluetooth", u"Copiar como ruta de acceso", u"Crear acceso directo", u"Pegar acceso directo", u"Anclar a Inicio", u"Desanclar de Inicio", u"Actualizar", u"Ver", u"%1 - Acceso directo", u"Acceso directo creado en el escritorio", u"Copiado en %1"}},
    {"fi", {u"Avaa", u"Avaa tiedostosijainti", u"Lähetä kohteeseen", u"Työpöytä (luo pikakuvake)", u"Pakattu kansio (ZIP)", u"Bluetooth-laite", u"Kopioi polkuna", u"Luo pikakuvake", u"Liitä pikakuvake", u"Kiinnitä aloitukseen", u"Irrota aloituksesta", u"Päivitä", u"Näytä", u"%1 - Pikakuvake", u"Pikakuvake luotu työpöydälle", u"Kopioitu kohteeseen %1"}},
    {"fr", {u"Ouvrir", u"Ouvrir l'emplacement du fichier", u"Envoyer vers", u"Bureau (créer un raccourci)", u"Dossier compressé (zip)", u"Périphérique Bluetooth", u"Copier en tant que chemin d'accès", u"Créer un raccourci", u"Coller le raccourci", u"Épingler à l'accueil", u"Détacher de l'accueil", u"Actualiser", u"Affichage", u"%1 - Raccourci", u"Raccourci créé sur le bureau", u"Copié dans %1"}},
    {"it", {u"Apri", u"Apri percorso file", u"Invia a", u"Desktop (crea collegamento)", u"Cartella compressa (zip)", u"Dispositivo Bluetooth", u"Copia come percorso", u"Crea collegamento", u"Incolla collegamento", u"Aggiungi a Start", u"Rimuovi da Start", u"Aggiorna", u"Visualizza", u"%1 - Collegamento", u"Collegamento creato sul desktop", u"Copiato in %1"}},
    {"ja", {u"開く", u"ファイルの場所を開く", u"送る", u"デスクトップ (ショートカットを作成)", u"圧縮 (zip 形式) フォルダー", u"Bluetooth デバイス", u"パスのコピー", u"ショートカットの作成", u"ショートカットの貼り付け", u"スタートにピン留め", u"スタートからピン留めを外す", u"最新の情報に更新", u"表示", u"%1 - ショートカット", u"デスクトップにショートカットを作成しました", u"%1 にコピーしました"}},
    {"ko", {u"열기", u"파일 위치 열기", u"보내기", u"바탕 화면에 바로 가기 만들기", u"압축(ZIP) 폴더", u"Bluetooth 장치", u"경로로 복사", u"바로 가기 만들기", u"바로 가기 붙여넣기", u"시작에 고정", u"시작에서 제거", u"새로 고침", u"보기", u"%1 - 바로 가기", u"바탕 화면에 바로 가기를 만들었습니다", u"복사한 위치: %1"}},
    {"nb", {u"Åpne", u"Åpne filplassering", u"Send til", u"Skrivebord (lag snarvei)", u"Komprimert mappe (zip)", u"Bluetooth-enhet", u"Kopier som bane", u"Lag snarvei", u"Lim inn snarvei", u"Fest til start", u"Løsne fra start", u"Oppdater", u"Vis", u"%1 - Snarvei", u"Snarveien er laget på skrivebordet", u"Kopiert til %1"}},
    {"nl", {u"Openen", u"Bestandslocatie openen", u"Kopiëren naar", u"Bureaublad (snelkoppeling maken)", u"Gecomprimeerde map (zip)", u"Bluetooth-apparaat", u"Als pad kopiëren", u"Snelkoppeling maken", u"Snelkoppeling plakken", u"Aan Start vastmaken", u"Van Start losmaken", u"Vernieuwen", u"Beeld", u"%1 - Snelkoppeling", u"Snelkoppeling gemaakt op het bureaublad", u"Gekopieerd naar %1"}},
    {"pl", {u"Otwórz", u"Otwórz lokalizację pliku", u"Wyślij do", u"Pulpit (utwórz skrót)", u"Folder skompresowany (zip)", u"Urządzenie Bluetooth", u"Kopiuj jako ścieżkę", u"Utwórz skrót", u"Wklej skrót", u"Przypnij do menu Start", u"Odepnij od menu Start", u"Odśwież", u"Widok", u"%1 — skrót", u"Utworzono skrót na pulpicie", u"Skopiowano do: %1"}},
    {"pt", {u"Abrir", u"Abrir localização do ficheiro", u"Enviar para", u"Ambiente de trabalho (criar atalho)", u"Pasta comprimida (zipada)", u"Dispositivo Bluetooth", u"Copiar como caminho", u"Criar atalho", u"Colar atalho", u"Afixar em Iniciar", u"Desafixar de Iniciar", u"Atualizar", u"Ver", u"%1 - Atalho", u"Atalho criado no ambiente de trabalho", u"Copiado para %1"}},
    {"pt_BR", {u"Abrir", u"Abrir local do arquivo", u"Enviar para", u"Área de trabalho (criar atalho)", u"Pasta compactada (zipada)", u"Dispositivo Bluetooth", u"Copiar como caminho", u"Criar atalho", u"Colar atalho", u"Fixar no início", u"Desafixar do início", u"Atualizar", u"Exibir", u"%1 - Atalho", u"Atalho criado na área de trabalho", u"Copiado para %1"}},
    {"ru", {u"Открыть", u"Расположение файла", u"Отправить", u"Рабочий стол (создать ярлык)", u"Сжатая ZIP-папка", u"Устройство Bluetooth", u"Копировать как путь", u"Создать ярлык", u"Вставить ярлык", u"Закрепить в меню", u"Открепить от меню", u"Обновить", u"Вид", u"%1 - Ярлык", u"Ярлык создан на рабочем столе", u"Скопировано в %1"}},
    {"sv", {u"Öppna", u"Öppna filens plats", u"Skicka till", u"Skrivbord (skapa genväg)", u"Komprimerad mapp (zip)", u"Bluetooth-enhet", u"Kopiera som sökväg", u"Skapa genväg", u"Klistra in genväg", u"Fäst på start", u"Lossa från start", u"Uppdatera", u"Visa", u"%1 - Genväg", u"Genvägen har skapats på skrivbordet", u"Kopierat till %1"}},
    {"tr", {u"Aç", u"Dosya konumunu aç", u"Gönder", u"Masaüstü (kısayol oluştur)", u"Sıkıştırılmış klasör (zip)", u"Bluetooth aygıtı", u"Yol olarak kopyala", u"Kısayol oluştur", u"Kısayol yapıştır", u"Başlangıca sabitle", u"Başlangıçtan kaldır", u"Yenile", u"Görünüm", u"%1 - Kısayol", u"Masaüstünde kısayol oluşturuldu", u"%1 konumuna kopyalandı"}},
    {"uk", {u"Відкрити", u"Розташування файлу", u"Надіслати", u"Робочий стіл (створити ярлик)", u"Стиснута папка (ZIP)", u"Пристрій Bluetooth", u"Копіювати як шлях", u"Створити ярлик", u"Вставити ярлик", u"Закріпити в меню", u"Відкріпити від меню", u"Оновити", u"Вигляд", u"%1 - Ярлик", u"Ярлик створено на робочому столі", u"Скопійовано до %1"}},
    {"zh_CN", {u"打开", u"打开文件所在的位置", u"发送到", u"桌面快捷方式", u"压缩文件夹 (zip)", u"蓝牙设备", u"复制为路径", u"创建快捷方式", u"粘贴快捷方式", u"固定到开始菜单", u"从开始菜单取消固定", u"刷新", u"查看", u"%1 - 快捷方式", u"已在桌面上创建快捷方式", u"已复制到 %1"}},
    {"zh_TW", {u"開啟", u"開啟檔案位置", u"傳送到", u"桌面 (建立捷徑)", u"壓縮的資料夾 (zip)", u"藍牙裝置", u"複製為路徑", u"建立捷徑", u"貼上捷徑", u"釘選到開始功能表", u"從開始功能表取消釘選", u"重新整理", u"檢視", u"%1 - 捷徑", u"已在桌面建立捷徑", u"已複製到 %1"}},
};

static const Language &mine()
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
        return *has(old ? QStringLiteral("zh_TW") : QStringLiteral("zh_CN"));
    }
    if (language == QLatin1String("nn") || language == QLatin1String("no")) {
        return *has(QStringLiteral("nb"));
    }
    const Language *found = has(locale);
    found = found ? found : has(language);
    return found ? *found : languages[0];
}

QString word(Word which)
{
    static const Language &language = mine();
    return QString::fromUtf16(language.words[size_t(which)]);
}
}
