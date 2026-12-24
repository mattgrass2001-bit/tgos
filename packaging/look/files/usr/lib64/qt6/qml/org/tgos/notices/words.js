.pragma library
// The words of the notices, the calendar and the other pop-ups that KDE's own translations do not have. Every other text comes from KDE's catalogs.
const WORDS = {
    en: ["Clear"],
    cs: ["Vymazat"],
    da: ["Ryd"],
    de: ["Löschen"],
    es: ["Borrar"],
    fi: ["Tyhjennä"],
    fr: ["Effacer"],
    it: ["Cancella"],
    ja: ["消去"],
    ko: ["지우기"],
    nb: ["Tøm"],
    nl: ["Wissen"],
    pl: ["Wyczyść"],
    pt: ["Limpar"],
    pt_BR: ["Limpar"],
    ru: ["Очистить"],
    sv: ["Rensa"],
    tr: ["Temizle"],
    uk: ["Очистити"],
    zh_CN: ["清除"],
    zh_TW: ["清除"],
};
const KEYS = ["clear"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
