.pragma library
// The words that KDE's own translations do not have. Every other text of the panel comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["Off", "Sound", "Power Mode", "Connecting…", "Couldn't connect", "Plugged in", "Stay Awake", "No internet", "Your mouse or keyboard will stop working.", "Turn Off"],
    cs: ["Vypnuto", "Zvuk", "Režim napájení", "Připojování…", "Nepodařilo se připojit", "Připojeno k napájení", "Neusínat", "Bez internetu", "Myš nebo klávesnice přestane fungovat.", "Vypnout"],
    da: ["Fra", "Lyd", "Strømtilstand", "Forbinder…", "Kunne ikke forbinde", "Tilsluttet strøm", "Hold vågen", "Intet internet", "Din mus eller dit tastatur holder op med at virke.", "Slå fra"],
    de: ["Aus", "Ton", "Energiemodus", "Wird verbunden …", "Verbindung fehlgeschlagen", "Am Stromnetz", "Wach bleiben", "Kein Internet", "Maus oder Tastatur funktionieren dann nicht mehr.", "Ausschalten"],
    es: ["Desactivado", "Sonido", "Modo de energía", "Conectando…", "No se pudo conectar", "Enchufado", "Mantener activo", "Sin internet", "El ratón o el teclado dejará de funcionar.", "Desactivar"],
    fi: ["Pois", "Ääni", "Virtatila", "Yhdistetään…", "Yhteys ei onnistunut", "Kytketty verkkovirtaan", "Pidä hereillä", "Ei internetyhteyttä", "Hiiri tai näppäimistö lakkaa toimimasta.", "Poista käytöstä"],
    fr: ["Désactivé", "Son", "Mode d'alimentation", "Connexion…", "Connexion impossible", "Branché", "Rester en éveil", "Pas d'Internet", "La souris ou le clavier ne fonctionnera plus.", "Désactiver"],
    it: ["Disattivato", "Audio", "Modalità energetica", "Connessione…", "Connessione non riuscita", "Collegato alla corrente", "Resta attivo", "Senza Internet", "Il mouse o la tastiera smetterà di funzionare.", "Disattiva"],
    ja: ["オフ", "サウンド", "電源モード", "接続中…", "接続できませんでした", "電源に接続中", "スリープしない", "インターネットなし", "マウスやキーボードが使えなくなります。", "オフにする"],
    ko: ["꺼짐", "소리", "전원 모드", "연결 중…", "연결하지 못했습니다", "전원에 연결됨", "절전 안 함", "인터넷 없음", "마우스나 키보드를 쓸 수 없게 됩니다.", "끄기"],
    nb: ["Av", "Lyd", "Strømmodus", "Kobler til…", "Kunne ikke koble til", "Koblet til strøm", "Hold våken", "Uten internett", "Musen eller tastaturet slutter å virke.", "Slå av"],
    nl: ["Uit", "Geluid", "Energiemodus", "Verbinden…", "Verbinden mislukt", "Aangesloten op netstroom", "Wakker blijven", "Geen internet", "Je muis of toetsenbord werkt dan niet meer.", "Uitschakelen"],
    pl: ["Wyłączone", "Dźwięk", "Tryb zasilania", "Łączenie…", "Nie udało się połączyć", "Podłączono zasilanie", "Nie usypiaj", "Brak internetu", "Mysz lub klawiatura przestanie działać.", "Wyłącz"],
    pt: ["Desligado", "Som", "Modo de energia", "A ligar…", "Não foi possível ligar", "Ligado à corrente", "Manter ativo", "Sem Internet", "O rato ou o teclado deixará de funcionar.", "Desligar"],
    pt_BR: ["Desligado", "Som", "Modo de energia", "Conectando…", "Não foi possível conectar", "Na tomada", "Manter ativo", "Sem internet", "O mouse ou o teclado vai parar de funcionar.", "Desligar"],
    ru: ["Выключено", "Звук", "Режим питания", "Подключение…", "Не удалось подключиться", "Питание от сети", "Не засыпать", "Нет интернета", "Мышь или клавиатура перестанет работать.", "Выключить"],
    sv: ["Av", "Ljud", "Energiläge", "Ansluter…", "Det gick inte att ansluta", "Ansluten till ström", "Håll vaken", "Inget internet", "Musen eller tangentbordet slutar fungera.", "Stäng av"],
    tr: ["Kapalı", "Ses", "Güç modu", "Bağlanıyor…", "Bağlanılamadı", "Prize takılı", "Uyanık kal", "İnternet yok", "Fareniz veya klavyeniz çalışmaz olacak.", "Kapat"],
    uk: ["Вимкнено", "Звук", "Режим живлення", "З'єднання…", "Не вдалося з'єднатися", "Живлення від мережі", "Не засинати", "Немає інтернету", "Миша або клавіатура перестане працювати.", "Вимкнути"],
    zh_CN: ["关闭", "声音", "电源模式", "正在连接…", "无法连接", "已接通电源", "保持唤醒", "无互联网", "鼠标或键盘将停止工作。", "关闭"],
    zh_TW: ["關閉", "音效", "電源模式", "正在連線…", "無法連線", "已接上電源", "保持喚醒", "沒有網際網路", "滑鼠或鍵盤將無法使用。", "關閉"],
};
const KEYS = ["off", "sound", "powerMode", "connecting", "failed", "pluggedIn", "stayAwake", "noInternet", "stops", "turnOff"];

// For a language without a line above: what comes closest in KDE's catalogs, [catalog, context, text]. What is missing there too is English
const KDES = {
    off: ["plasmanetworkmanagement-libs", "", "Off"], sound: ["kcm_plasmakeyboard", "", "Sound"], powerMode: ["plasma_applet_org.kde.plasma.battery", "", "Power Profile"],
    connecting: ["plasmanetworkmanagement-libs", "", "Connecting"], failed: ["plasma_applet_org.kde.plasma.bluetooth", "", "Connection failed"], pluggedIn: ["plasma_engine_soliddevice", "", "Plugged In"],
};

function of(locale, ask) {
    const own = WORDS[locale] ?? (/^zh_(HK|MO|TW|Hant)/.test(locale) ? WORDS.zh_TW : locale.startsWith("zh") ? WORDS.zh_CN : WORDS[locale.split("_")[0]] ?? (/^n[no]/.test(locale) ? WORDS.nb : null));
    const words = {};
    KEYS.forEach((key, i) => {
        const kde = own || locale.startsWith("en") || locale === "C" || !KDES[key] ? "" : ask(...KDES[key]);
        words[key] = own?.[i] ?? (kde && kde !== KDES[key][2] ? kde : WORDS.en[i]);
    });
    if (locale.startsWith("en")) {
        words.quiet = "Do Not Disturb";              // KDE writes it in another way than the line below it
    }
    return words;
}
