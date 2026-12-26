.pragma library
// The words that KDE's own translations do not have. Every other text of these screens comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["That password didn't work. Try again.", "Power", "Num Lock is off", "Or use your fingerprint", "This is taking longer than usual.", "Password (optional)"],
    cs: ["Heslo nesouhlasí. Zkuste to znovu.", "Napájení", "Num Lock je vypnutý", "Nebo použijte otisk prstu", "Trvá to déle než obvykle.", "Heslo (nepovinné)"],
    da: ["Adgangskoden virkede ikke. Prøv igen.", "Tænd/sluk", "Num Lock er slået fra", "Eller brug dit fingeraftryk", "Det tager længere tid end normalt.", "Adgangskode (valgfri)"],
    de: ["Das Passwort stimmt nicht. Versuch es noch einmal.", "Ein/Aus", "Num Lock ist aus", "Oder nimm deinen Fingerabdruck", "Das dauert länger als sonst.", "Passwort (optional)"],
    es: ["La contraseña no es correcta. Inténtalo de nuevo.", "Energía", "Bloq Núm está desactivado", "O usa tu huella", "Está tardando más de lo normal.", "Contraseña (opcional)"],
    fi: ["Salasana ei kelvannut. Yritä uudelleen.", "Virta", "Num Lock ei ole päällä", "Tai käytä sormenjälkeäsi", "Tämä kestää tavallista kauemmin.", "Salasana (valinnainen)"],
    fr: ["Le mot de passe ne convient pas. Réessayez.", "Alimentation", "Verr. num. est désactivé", "Ou utilisez votre empreinte", "Cela prend plus de temps que d'habitude.", "Mot de passe (facultatif)"],
    it: ["La password non è corretta. Riprova.", "Arresta", "Bloc Num è disattivato", "Oppure usa l'impronta", "Ci vuole più tempo del solito.", "Password (facoltativa)"],
    ja: ["パスワードが違います。もう一度入力してください。", "電源", "Num Lock がオフです", "または指紋を使います", "いつもより時間がかかっています。", "パスワード（任意）"],
    ko: ["암호가 맞지 않습니다. 다시 시도하세요.", "전원", "Num Lock이 꺼져 있습니다", "또는 지문을 사용하세요", "평소보다 오래 걸리고 있습니다.", "암호(선택 사항)"],
    nb: ["Passordet stemte ikke. Prøv igjen.", "Av/på", "Num Lock er av", "Eller bruk fingeravtrykket ditt", "Dette tar lengre tid enn vanlig.", "Passord (valgfritt)"],
    nl: ["Het wachtwoord klopt niet. Probeer het opnieuw.", "Aan/uit", "Num Lock staat uit", "Of gebruik je vingerafdruk", "Dit duurt langer dan normaal.", "Wachtwoord (optioneel)"],
    pl: ["Hasło się nie zgadza. Spróbuj ponownie.", "Zasilanie", "Num Lock jest wyłączony", "Lub użyj odcisku palca", "Trwa to dłużej niż zwykle.", "Hasło (opcjonalnie)"],
    pt: ["A palavra-passe não está certa. Tente novamente.", "Energia", "O Num Lock está desligado", "Ou use a sua impressão digital", "Está a demorar mais do que o normal.", "Palavra-passe (opcional)"],
    pt_BR: ["A senha não está certa. Tente de novo.", "Energia", "O Num Lock está desligado", "Ou use sua impressão digital", "Está demorando mais que o normal.", "Senha (opcional)"],
    ru: ["Пароль не подошёл. Попробуйте ещё раз.", "Питание", "Num Lock выключен", "Или приложите палец", "Это занимает больше времени, чем обычно.", "Пароль (необязательно)"],
    sv: ["Lösenordet stämde inte. Försök igen.", "Av/på", "Num Lock är av", "Eller använd ditt fingeravtryck", "Det tar längre tid än vanligt.", "Lösenord (valfritt)"],
    tr: ["Parola doğru değil. Yeniden deneyin.", "Güç", "Num Lock kapalı", "Ya da parmak izinizi kullanın", "Bu, her zamankinden uzun sürüyor.", "Parola (isteğe bağlı)"],
    uk: ["Пароль не підійшов. Спробуйте ще раз.", "Живлення", "Num Lock вимкнено", "Або скористайтеся відбитком пальця", "Це триває довше, ніж зазвичай.", "Пароль (необов'язково)"],
    zh_CN: ["密码不正确，请重试。", "电源", "Num Lock 已关闭", "或使用指纹", "用时比平常更长。", "密码（可选）"],
    zh_TW: ["密碼不正確，請再試一次。", "電源", "Num Lock 已關閉", "或使用指紋", "花費的時間比平常久。", "密碼（選填）"],
};
const KEYS = ["wrong", "power", "numbers", "finger", "slow", "optional"];

function of(locale) {
    const own = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? /HK|MO|Hant/.test(locale) ? WORDS.zh_TW : WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : locale === "C" ? WORDS.en : null);
    const list = own ?? WORDS.en, words = { own: own !== null };
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
