.pragma library
// The words of the notices, the calendar and the other pop-ups that KDE's own translations do not have. Every other text comes from KDE's catalogs.
const WORDS = {
    en: ["Clear", "Notifications"],
    cs: ["Vymazat", "Oznámení"],
    da: ["Ryd", "Notifikationer"],
    de: ["Löschen", "Benachrichtigungen"],
    es: ["Borrar", "Notificaciones"],
    fi: ["Tyhjennä", "Ilmoitukset"],
    fr: ["Effacer", "Notifications"],
    it: ["Cancella", "Notifiche"],
    ja: ["消去", "通知"],
    ko: ["지우기", "알림"],
    nb: ["Tøm", "Varsler"],
    nl: ["Wissen", "Meldingen"],
    pl: ["Wyczyść", "Powiadomienia"],
    pt: ["Limpar", "Notificações"],
    pt_BR: ["Limpar", "Notificações"],
    ru: ["Очистить", "Уведомления"],
    sv: ["Rensa", "Aviseringar"],
    tr: ["Temizle", "Bildirimler"],
    uk: ["Очистити", "Сповіщення"],
    zh_CN: ["清除", "通知"],
    zh_TW: ["清除", "通知"],
};
const KEYS = ["clear", "notices"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
