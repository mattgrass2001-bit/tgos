.pragma library
// The words that KDE's own translations do not have. Every other text of the panel comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["Off", "Sound", "Power Mode", "Connecting…", "Couldn't connect", "Plugged in"],
    cs: ["Vypnuto", "Zvuk", "Režim napájení", "Připojování…", "Nepodařilo se připojit", "Připojeno k napájení"],
    da: ["Fra", "Lyd", "Strømtilstand", "Forbinder…", "Kunne ikke forbinde", "Tilsluttet strøm"],
    de: ["Aus", "Ton", "Energiemodus", "Wird verbunden …", "Verbindung fehlgeschlagen", "Am Stromnetz"],
    es: ["Desactivado", "Sonido", "Modo de energía", "Conectando…", "No se pudo conectar", "Enchufado"],
    fi: ["Pois", "Ääni", "Virtatila", "Yhdistetään…", "Yhteys ei onnistunut", "Kytketty verkkovirtaan"],
    fr: ["Désactivé", "Son", "Mode d'alimentation", "Connexion…", "Connexion impossible", "Branché"],
    it: ["Disattivato", "Audio", "Modalità energetica", "Connessione…", "Connessione non riuscita", "Collegato alla corrente"],
    ja: ["オフ", "サウンド", "電源モード", "接続中…", "接続できませんでした", "電源に接続中"],
    ko: ["꺼짐", "소리", "전원 모드", "연결 중…", "연결하지 못했습니다", "전원에 연결됨"],
    nb: ["Av", "Lyd", "Strømmodus", "Kobler til…", "Kunne ikke koble til", "Koblet til strøm"],
    nl: ["Uit", "Geluid", "Energiemodus", "Verbinden…", "Verbinden mislukt", "Aangesloten op netstroom"],
    pl: ["Wyłączone", "Dźwięk", "Tryb zasilania", "Łączenie…", "Nie udało się połączyć", "Podłączono zasilanie"],
    pt: ["Desligado", "Som", "Modo de energia", "A ligar…", "Não foi possível ligar", "Ligado à corrente"],
    pt_BR: ["Desligado", "Som", "Modo de energia", "Conectando…", "Não foi possível conectar", "Na tomada"],
    ru: ["Выключено", "Звук", "Режим питания", "Подключение…", "Не удалось подключиться", "Питание от сети"],
    sv: ["Av", "Ljud", "Energiläge", "Ansluter…", "Det gick inte att ansluta", "Ansluten till ström"],
    tr: ["Kapalı", "Ses", "Güç modu", "Bağlanıyor…", "Bağlanılamadı", "Prize takılı"],
    uk: ["Вимкнено", "Звук", "Режим живлення", "З'єднання…", "Не вдалося з'єднатися", "Живлення від мережі"],
    zh_CN: ["关闭", "声音", "电源模式", "正在连接…", "无法连接", "已接通电源"],
    zh_TW: ["關閉", "音效", "電源模式", "正在連線…", "無法連線", "已接上電源"],
};
const KEYS = ["off", "sound", "powerMode", "connecting", "failed", "pluggedIn"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    if (locale.startsWith("en")) {
        words.quiet = "Do Not Disturb";              // KDE writes it in another way than the line below it
    }
    return words;
}
