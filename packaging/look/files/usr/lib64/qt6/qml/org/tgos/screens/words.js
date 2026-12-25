.pragma library
// The words of the choice of screens that KDE's own translations do not have. Every other text comes from KDE's catalogs.
const WORDS = {
    en: ["Set up more than two screens in the display settings."],
    cs: ["Více než dvě obrazovky nastavíte v nastavení zobrazení."],
    da: ["Indstil mere end to skærme i skærmindstillingerne."],
    de: ["Mehr als zwei Bildschirme werden in den Anzeige-Einstellungen eingerichtet."],
    es: ["Configura más de dos pantallas en los ajustes de pantalla."],
    fi: ["Määritä useampi kuin kaksi näyttöä näyttöasetuksissa."],
    fr: ["Configurez plus de deux écrans dans les paramètres d’affichage."],
    it: ["Configura più di due schermi nelle impostazioni dello schermo."],
    ja: ["3 台以上の画面は、ディスプレイ設定で設定します。"],
    ko: ["화면이 세 개 이상이면 디스플레이 설정에서 설정하세요."],
    nb: ["Sett opp mer enn to skjermer i skjerminnstillingene."],
    nl: ["Stel meer dan twee schermen in bij de scherminstellingen."],
    pl: ["Więcej niż dwa ekrany skonfigurujesz w ustawieniach ekranu."],
    pt: ["Configure mais de dois ecrãs nas definições do ecrã."],
    pt_BR: ["Configure mais de duas telas nas configurações de tela."],
    ru: ["Больше двух экранов настраивается в параметрах экрана."],
    sv: ["Ställ in fler än två skärmar i skärminställningarna."],
    tr: ["İkiden fazla ekranı görüntü ayarlarından ayarlayın."],
    uk: ["Більше двох екранів налаштовується в параметрах екрана."],
    zh_CN: ["超过两个屏幕时，请在显示设置中设置。"],
    zh_TW: ["超過兩個螢幕時，請在顯示設定中設定。"],
};
const KEYS = ["many"];

// KDE's program hands over the names of the layouts, and has these in English only
const LAYOUTS = {
    de: { "Only use external screen": "Nur externen Bildschirm verwenden" },
    fr: { "Only use external screen": "Utiliser uniquement l’écran externe" },
    it: { "Only use external screen": "Usa solo lo schermo esterno" },
    nb: { "Only use external screen": "Bruk bare ekstern skjerm", "Only use built-in screen": "Bruk bare innebygd skjerm", "Mirror screens": "Speil skjermene",
        "Extend to left of built-in screen": "Utvid til venstre for innebygd skjerm", "Extend to right of built-in screen": "Utvid til høyre for innebygd skjerm" },
    pt: { "Only use external screen": "Usar apenas o ecrã externo", "Only use built-in screen": "Usar apenas o ecrã incorporado", "Mirror screens": "Duplicar os ecrãs",
        "Extend to left of built-in screen": "Estender para a esquerda do ecrã incorporado", "Extend to right of built-in screen": "Estender para a direita do ecrã incorporado" },
};

function of(locale) {
    const list = WORDS[locale] ?? WORDS[near(locale)] ?? WORDS.en;
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
function label(locale, text) {
    return LAYOUTS[near(locale)]?.[text] ?? text;
}
function near(locale) {
    return /^zh_(HK|MO|TW|Hant)/.test(locale) ? "zh_TW" : locale.startsWith("zh") ? "zh_CN" : /^n[no]/.test(locale) ? "nb" : locale.split("_")[0];
}
