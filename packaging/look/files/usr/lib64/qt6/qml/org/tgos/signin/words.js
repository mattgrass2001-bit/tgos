.pragma library
// The words that KDE's own translations do not have. Every other text of these screens comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["That password didn't work. Try again.", "Power"],
    cs: ["Heslo nesouhlasí. Zkuste to znovu.", "Napájení"],
    da: ["Adgangskoden virkede ikke. Prøv igen.", "Tænd/sluk"],
    de: ["Das Passwort stimmt nicht. Versuch es noch einmal.", "Ein/Aus"],
    es: ["La contraseña no es correcta. Inténtalo de nuevo.", "Energía"],
    fi: ["Salasana ei kelvannut. Yritä uudelleen.", "Virta"],
    fr: ["Le mot de passe ne convient pas. Réessayez.", "Alimentation"],
    it: ["La password non è corretta. Riprova.", "Arresta"],
    ja: ["パスワードが違います。もう一度入力してください。", "電源"],
    ko: ["비밀번호가 맞지 않습니다. 다시 시도하세요.", "전원"],
    nb: ["Passordet stemte ikke. Prøv igjen.", "Av/på"],
    nl: ["Het wachtwoord klopt niet. Probeer het opnieuw.", "Aan/uit"],
    pl: ["Hasło się nie zgadza. Spróbuj ponownie.", "Zasilanie"],
    pt: ["A palavra-passe não está certa. Tente novamente.", "Energia"],
    pt_BR: ["A senha não está certa. Tente de novo.", "Energia"],
    ru: ["Пароль не подошёл. Попробуйте ещё раз.", "Питание"],
    sv: ["Lösenordet stämde inte. Försök igen.", "Av/på"],
    tr: ["Parola doğru değil. Yeniden deneyin.", "Güç"],
    uk: ["Пароль не підійшов. Спробуйте ще раз.", "Живлення"],
    zh_CN: ["密码不正确，请重试。", "电源"],
    zh_TW: ["密碼不正確，請再試一次。", "電源"],
};
const KEYS = ["wrong", "power"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
