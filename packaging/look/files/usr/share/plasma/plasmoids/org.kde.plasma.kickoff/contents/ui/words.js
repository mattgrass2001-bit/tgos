.pragma library
// The words that KDE's own translations do not have. Every other text of the menu comes from KDE's catalogs, in every language that KDE has.
const WORDS = {
    en: ["Keep playing", "Pinned", "All apps", "Starting %1", "Pin to start", "Unpin from start", "Search", "Power", "Account", "Don't show here", "Show hidden games"],
    cs: ["Pokračovat ve hře", "Připnuté", "Všechny aplikace", "Spouští se %1", "Připnout na start", "Odepnout ze startu", "Hledat", "Napájení", "Účet", "Nezobrazovat zde", "Zobrazit skryté hry"],
    da: ["Spil videre", "Fastgjort", "Alle apps", "Starter %1", "Fastgør til start", "Frigør fra start", "Søg", "Tænd/sluk", "Konto", "Vis ikke her", "Vis skjulte spil"],
    de: ["Weiterspielen", "Angeheftet", "Alle Apps", "%1 wird gestartet", "An Start anheften", "Von Start lösen", "Suchen", "Ein/Aus", "Konto", "Hier nicht anzeigen", "Ausgeblendete Spiele anzeigen"],
    es: ["Seguir jugando", "Anclado", "Todas las aplicaciones", "Iniciando %1", "Anclar a Inicio", "Desanclar de Inicio", "Buscar", "Energía", "Cuenta", "No mostrar aquí", "Mostrar juegos ocultos"],
    fi: ["Jatka pelaamista", "Kiinnitetyt", "Kaikki sovellukset", "Käynnistetään %1", "Kiinnitä aloitukseen", "Irrota aloituksesta", "Haku", "Virta", "Tili", "Älä näytä tässä", "Näytä piilotetut pelit"],
    fr: ["Reprendre la partie", "Épinglées", "Toutes les applications", "Démarrage de %1", "Épingler à l'accueil", "Détacher de l'accueil", "Rechercher", "Alimentation", "Compte", "Ne pas afficher ici", "Afficher les jeux masqués"],
    it: ["Continua a giocare", "Aggiunte", "Tutte le app", "Avvio di %1", "Aggiungi a Start", "Rimuovi da Start", "Cerca", "Arresta", "Account", "Non mostrare qui", "Mostra i giochi nascosti"],
    ja: ["プレイを続ける", "ピン留め", "すべてのアプリ", "%1 を起動しています", "スタートにピン留め", "スタートからピン留めを外す", "検索", "電源", "アカウント", "ここに表示しない", "非表示のゲームを表示"],
    ko: ["이어서 플레이", "고정됨", "모든 앱", "%1 시작 중", "시작에 고정", "시작에서 제거", "검색", "전원", "계정", "여기에 표시 안 함", "숨긴 게임 표시"],
    nb: ["Fortsett å spille", "Festet", "Alle apper", "Starter %1", "Fest til start", "Løsne fra start", "Søk", "Av/på", "Konto", "Ikke vis her", "Vis skjulte spill"],
    nl: ["Verder spelen", "Vastgemaakt", "Alle apps", "%1 wordt gestart", "Aan Start vastmaken", "Van Start losmaken", "Zoeken", "Aan/uit", "Account", "Hier niet tonen", "Verborgen games tonen"],
    pl: ["Graj dalej", "Przypięte", "Wszystkie aplikacje", "Uruchamianie: %1", "Przypnij do menu Start", "Odepnij od menu Start", "Szukaj", "Zasilanie", "Konto", "Nie pokazuj tutaj", "Pokaż ukryte gry"],
    pt: ["Continuar a jogar", "Afixadas", "Todas as aplicações", "A iniciar %1", "Afixar em Iniciar", "Desafixar de Iniciar", "Procurar", "Energia", "Conta", "Não mostrar aqui", "Mostrar jogos ocultos"],
    pt_BR: ["Continuar jogando", "Fixados", "Todos os aplicativos", "Iniciando %1", "Fixar no início", "Desafixar do início", "Pesquisar", "Energia", "Conta", "Não mostrar aqui", "Mostrar jogos ocultos"],
    ru: ["Продолжить игру", "Закреплённые", "Все приложения", "Запускается %1", "Закрепить в меню", "Открепить от меню", "Поиск", "Питание", "Учётная запись", "Не показывать здесь", "Показать скрытые игры"],
    sv: ["Fortsätt spela", "Fästa", "Alla appar", "Startar %1", "Fäst på start", "Lossa från start", "Sök", "Av/på", "Konto", "Visa inte här", "Visa dolda spel"],
    tr: ["Oynamaya devam et", "Sabitlenenler", "Tüm uygulamalar", "%1 başlatılıyor", "Başlangıca sabitle", "Başlangıçtan kaldır", "Ara", "Güç", "Hesap", "Burada gösterme", "Gizli oyunları göster"],
    uk: ["Продовжити гру", "Закріплені", "Усі програми", "Запускається %1", "Закріпити в меню", "Відкріпити від меню", "Пошук", "Живлення", "Обліковий запис", "Не показувати тут", "Показати приховані ігри"],
    zh_CN: ["继续游戏", "已固定", "所有应用", "正在启动 %1", "固定到开始菜单", "从开始菜单取消固定", "搜索", "电源", "账户", "不在此处显示", "显示已隐藏的游戏"],
    zh_TW: ["繼續遊玩", "已釘選", "所有應用程式", "正在啟動 %1", "釘選到開始功能表", "從開始功能表取消釘選", "搜尋", "電源", "帳戶", "不要在此顯示", "顯示已隱藏的遊戲"],
};
const KEYS = ["keepPlaying", "pinned", "allApps", "starting", "pin", "unpin", "search", "power", "account", "hideGame", "showGames"];

function of(locale) {
    const list = WORDS[locale] ?? WORDS[locale.split("_")[0]] ?? (locale.startsWith("zh") ? WORDS.zh_CN : locale.startsWith("no") || locale.startsWith("nn") ? WORDS.nb : WORDS.en);
    const words = {};
    KEYS.forEach((key, i) => words[key] = list[i]);
    return words;
}
