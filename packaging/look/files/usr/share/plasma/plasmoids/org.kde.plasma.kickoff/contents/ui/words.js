.pragma library
// The words that KDE's own translations do not have. Every other text of the menu comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["Keep playing", "Pinned", "All apps", "Starting %1", "Pin to start", "Unpin from start", "Search", "Power", "Account"],
    cs: ["Pokračovat ve hře", "Připnuté", "Všechny aplikace", "Spouští se %1", "Připnout na start", "Odepnout ze startu", "Hledat", "Napájení", "Účet"],
    da: ["Spil videre", "Fastgjort", "Alle apps", "Starter %1", "Fastgør til start", "Frigør fra start", "Søg", "Tænd/sluk", "Konto"],
    de: ["Weiterspielen", "Angeheftet", "Alle Apps", "%1 wird gestartet", "An Start anheften", "Von Start lösen", "Suchen", "Ein/Aus", "Konto"],
    es: ["Seguir jugando", "Anclado", "Todas las aplicaciones", "Iniciando %1", "Anclar a Inicio", "Desanclar de Inicio", "Buscar", "Energía", "Cuenta"],
    fi: ["Jatka pelaamista", "Kiinnitetyt", "Kaikki sovellukset", "Käynnistetään %1", "Kiinnitä aloitukseen", "Irrota aloituksesta", "Haku", "Virta", "Tili"],
    fr: ["Reprendre la partie", "Épinglées", "Toutes les applications", "Démarrage de %1", "Épingler à l'accueil", "Détacher de l'accueil", "Rechercher", "Alimentation", "Compte"],
    it: ["Continua a giocare", "Aggiunte", "Tutte le app", "Avvio di %1", "Aggiungi a Start", "Rimuovi da Start", "Cerca", "Arresta", "Account"],
    ja: ["プレイを続ける", "ピン留め", "すべてのアプリ", "%1 を起動しています", "スタートにピン留め", "スタートからピン留めを外す", "検索", "電源", "アカウント"],
    ko: ["이어서 플레이", "고정됨", "모든 앱", "%1 시작 중", "시작에 고정", "시작에서 제거", "검색", "전원", "계정"],
    nb: ["Fortsett å spille", "Festet", "Alle apper", "Starter %1", "Fest til start", "Løsne fra start", "Søk", "Av/på", "Konto"],
    nl: ["Verder spelen", "Vastgemaakt", "Alle apps", "%1 wordt gestart", "Aan Start vastmaken", "Van Start losmaken", "Zoeken", "Aan/uit", "Account"],
    pl: ["Graj dalej", "Przypięte", "Wszystkie aplikacje", "Uruchamianie: %1", "Przypnij do menu Start", "Odepnij od menu Start", "Szukaj", "Zasilanie", "Konto"],
    pt: ["Continuar a jogar", "Afixadas", "Todas as aplicações", "A iniciar %1", "Afixar em Iniciar", "Desafixar de Iniciar", "Procurar", "Energia", "Conta"],
    pt_BR: ["Continuar jogando", "Fixados", "Todos os aplicativos", "Iniciando %1", "Fixar no início", "Desafixar do início", "Pesquisar", "Energia", "Conta"],
    ru: ["Продолжить игру", "Закреплённые", "Все приложения", "Запускается %1", "Закрепить в меню", "Открепить от меню", "Поиск", "Питание", "Учётная запись"],
    sv: ["Fortsätt spela", "Fästa", "Alla appar", "Startar %1", "Fäst på start", "Lossa från start", "Sök", "Av/på", "Konto"],
    tr: ["Oynamaya devam et", "Sabitlenenler", "Tüm uygulamalar", "%1 başlatılıyor", "Başlangıca sabitle", "Başlangıçtan kaldır", "Ara", "Güç", "Hesap"],
    uk: ["Продовжити гру", "Закріплені", "Усі програми", "Запускається %1", "Закріпити в меню", "Відкріпити від меню", "Пошук", "Живлення", "Обліковий запис"],
    zh_CN: ["继续游戏", "已固定", "所有应用", "正在启动 %1", "固定到开始菜单", "从开始菜单取消固定", "搜索", "电源", "账户"],
    zh_TW: ["繼續遊玩", "已釘選", "所有應用程式", "正在啟動 %1", "釘選到開始功能表", "從開始功能表取消釘選", "搜尋", "電源", "帳戶"],
};
const KEYS = ["keepPlaying", "pinned", "allApps", "starting", "pin", "unpin", "search", "power", "account"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
