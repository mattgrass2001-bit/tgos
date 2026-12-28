.pragma library
// The words that KDE's own translations do not have in all of our languages. Every other text of the tray comes from KDE's catalog.
const WORDS = {
    en: ["Hidden Icons", "Nothing is hidden", "Quit %1"],
    cs: ["Skryté ikony", "Nic není skryto", "Ukončit %1"],
    da: ["Skjulte ikoner", "Intet er skjult", "Luk %1 ned"],
    de: ["Ausgeblendete Symbole", "Nichts ist ausgeblendet", "%1 beenden"],
    es: ["Iconos ocultos", "No hay nada oculto", "Salir de %1"],
    fi: ["Piilotetut kuvakkeet", "Mitään ei ole piilotettu", "Lopeta %1"],
    fr: ["Icônes masquées", "Rien n'est masqué", "Quitter %1"],
    it: ["Icone nascoste", "Niente è nascosto", "Chiudi %1"],
    ja: ["非表示のアイコン", "非表示のアイコンはありません", "%1 を終了"],
    ko: ["숨은 아이콘", "숨은 아이콘 없음", "%1 끝내기"],
    nb: ["Skjulte ikoner", "Ingenting er skjult", "Avslutt %1"],
    nl: ["Verborgen pictogrammen", "Er is niets verborgen", "%1 verlaten"],
    pl: ["Ukryte ikony", "Nic nie jest ukryte", "Zakończ %1"],
    pt: ["Ícones escondidos", "Nada está escondido", "Sair do %1"],
    pt_BR: ["Ícones ocultos", "Nada está oculto", "Sair do %1"],
    ru: ["Скрытые значки", "Ничего не скрыто", "Выйти из %1"],
    sv: ["Dolda ikoner", "Inget är dolt", "Avsluta %1"],
    tr: ["Gizli simgeler", "Gizli bir şey yok", "Çık: %1"],
    uk: ["Приховані піктограми", "Нічого не приховано", "Вийти з %1"],
    zh_CN: ["隐藏的图标", "没有隐藏的图标", "退出 %1"],
    zh_TW: ["隱藏的圖示", "沒有隱藏的圖示", "離開 %1"],
};
const KEYS = ["hidden", "none", "quit"];

// For a language without a line above: what comes closest in KDE's catalog, [catalog, context, text]. What is missing there too is English
const KDES = { hidden: ["plasma_applet_org.kde.plasma.systemtray", "", "Status and Notifications"], quit: ["plasma_applet_org.kde.plasma.systemtray", "@action:inmenu", "Quit %1"] };

function of(locale, ask) {
    const own = WORDS[locale] ?? (/^zh_(HK|MO|TW|Hant)/.test(locale) ? WORDS.zh_TW : locale.startsWith("zh") ? WORDS.zh_CN : WORDS[locale.split("_")[0]] ?? (/^n[no]/.test(locale) ? WORDS.nb : locale === "C" ? WORDS.en : null));
    const words = {};
    KEYS.forEach((key, i) => {
        const kde = own || !KDES[key] ? "" : ask(...KDES[key]);
        words[key] = own?.[i] ?? (kde && kde !== KDES[key][2] ? kde : WORDS.en[i]);
    });
    return words;
}
