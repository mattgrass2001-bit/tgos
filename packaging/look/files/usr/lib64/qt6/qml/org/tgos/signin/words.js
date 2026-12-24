.pragma library
// The words that KDE's own translations do not have. Every other text of these screens comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["That password didn't work. Try again.", "Power", "Num Lock is off", "Or use your fingerprint"],
    cs: ["Heslo nesouhlasí. Zkuste to znovu.", "Napájení", "Num Lock je vypnutý", "Nebo použijte otisk prstu"],
    da: ["Adgangskoden virkede ikke. Prøv igen.", "Tænd/sluk", "Num Lock er slået fra", "Eller brug dit fingeraftryk"],
    de: ["Das Passwort stimmt nicht. Versuch es noch einmal.", "Ein/Aus", "Num Lock ist aus", "Oder nimm deinen Fingerabdruck"],
    es: ["La contraseña no es correcta. Inténtalo de nuevo.", "Energía", "Bloq Núm está desactivado", "O usa tu huella"],
    fi: ["Salasana ei kelvannut. Yritä uudelleen.", "Virta", "Num Lock ei ole päällä", "Tai käytä sormenjälkeäsi"],
    fr: ["Le mot de passe ne convient pas. Réessayez.", "Alimentation", "Verr. num. est désactivé", "Ou utilisez votre empreinte"],
    it: ["La password non è corretta. Riprova.", "Arresta", "Bloc Num è disattivato", "Oppure usa l'impronta"],
    ja: ["パスワードが違います。もう一度入力してください。", "電源", "Num Lock がオフです", "または指紋を使います"],
    ko: ["비밀번호가 맞지 않습니다. 다시 시도하세요.", "전원", "Num Lock이 꺼져 있습니다", "또는 지문을 사용하세요"],
    nb: ["Passordet stemte ikke. Prøv igjen.", "Av/på", "Num Lock er av", "Eller bruk fingeravtrykket ditt"],
    nl: ["Het wachtwoord klopt niet. Probeer het opnieuw.", "Aan/uit", "Num Lock staat uit", "Of gebruik je vingerafdruk"],
    pl: ["Hasło się nie zgadza. Spróbuj ponownie.", "Zasilanie", "Num Lock jest wyłączony", "Lub użyj odcisku palca"],
    pt: ["A palavra-passe não está certa. Tente novamente.", "Energia", "O Num Lock está desligado", "Ou use a sua impressão digital"],
    pt_BR: ["A senha não está certa. Tente de novo.", "Energia", "O Num Lock está desligado", "Ou use sua impressão digital"],
    ru: ["Пароль не подошёл. Попробуйте ещё раз.", "Питание", "Num Lock выключен", "Или приложите палец"],
    sv: ["Lösenordet stämde inte. Försök igen.", "Av/på", "Num Lock är av", "Eller använd ditt fingeravtryck"],
    tr: ["Parola doğru değil. Yeniden deneyin.", "Güç", "Num Lock kapalı", "Ya da parmak izinizi kullanın"],
    uk: ["Пароль не підійшов. Спробуйте ще раз.", "Живлення", "Num Lock вимкнено", "Або скористайтеся відбитком пальця"],
    zh_CN: ["密码不正确，请重试。", "电源", "Num Lock 已关闭", "或使用指纹"],
    zh_TW: ["密碼不正確，請再試一次。", "電源", "Num Lock 已關閉", "或使用指紋"],
};
const KEYS = ["wrong", "power", "numbers", "finger"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
