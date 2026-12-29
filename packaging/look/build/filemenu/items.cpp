// The menu of a right click on files, folders and the empty space of a folder, in Files and on the desktop: what Windows 10 offers there and KDE does not, in Windows' order.
//
// KIO asks a plugin only for entries and puts them near the end. This one also needs the menu itself, to sort it: Qt tells a QWidgetAction which menu it is put into. Right
// before that menu opens, its entries are taken out and put back in groups. An entry that this file does not know stays, in the group for the kind of file. A menu without
// the entries that every menu of Files and of the desktop has (somebody else's, or a new KDE's) is left as it is, with our entries where KIO has put them.
#include "shortcut.h"
#include "words.h"

#include <KDesktopFile>
#include <KAbstractFileItemActionPlugin>
#include <KFileItem>
#include <KFileItemListProperties>
#include <KIO/CommandLauncherJob>
#include <KIO/CopyJob>
#include <KIO/FileUndoManager>
#include <KIO/JobUiDelegateFactory>
#include <KIO/OpenFileManagerWindowJob>
#include <KIO/OpenUrlJob>
#include <KJobUiDelegate>
#include <KJobWidgets>
#include <KLocalizedString>
#include <KPluginFactory>
#include <KService>
#include <KSystemClipboard>
#include <KUrlMimeData>

#include <Solid/Device>
#include <Solid/StorageAccess>
#include <Solid/StorageDrive>
#include <Solid/StorageVolume>

#include <QAction>
#include <QCursor>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QMenu>
#include <QMimeData>
#include <QMimeDatabase>
#include <QPointer>
#include <QRegularExpression>
#include <QScreen>
#include <QStandardPaths>
#include <QTimer>
#include <QWidgetAction>

namespace Tgos
{
namespace
{
//! an entry that is never seen and learns which menu it is in
class Marker : public QWidgetAction
{
public:
    Marker(QObject *parent, std::function<void(QMenu *)> found)
        : QWidgetAction(parent)
        , m_found(std::move(found))
    {
        setVisible(false);
        setSeparator(true); // Files' bar for selecting shows the entries that nobody sees too, when it has room: a line there, and not an empty button
    }

protected:
    QWidget *createWidget(QWidget *parent) override
    {
        if (const auto menu = qobject_cast<QMenu *>(parent); menu) {
            m_found(menu);
        }
        return nullptr;
    }

private:
    std::function<void(QMenu *)> m_found;
};

enum class Kind {
    Other,
    Open, // "Open with NAME"
    OpenWith, // the programs below it, or the window with all of them
    Place, // in a new tab, a new window
    New,
    Target,
    Cut,
    Copy,
    CopyPath,
    Paste,
    Rename,
    Duplicate,
    Places,
    Delete,
    Properties,
    Terminal,
    View,
    Sort,
    Undo,
    Restore,
    Separator,
};

Kind kindOf(const QAction *action)
{
    static const QHash<QString, Kind> names{
        {QStringLiteral("openwith"), Kind::Open},
        {QStringLiteral("openWith_submenu"), Kind::OpenWith},
        {QStringLiteral("openwith_browse"), Kind::OpenWith},
        {QStringLiteral("open_in_new_tab"), Kind::Place},
        {QStringLiteral("open_in_new_tabs"), Kind::Place},
        {QStringLiteral("open_in_new_window"), Kind::Place},
        {QStringLiteral("open_in_split_view"), Kind::Place},
        {QStringLiteral("new_menu"), Kind::New},
        {QStringLiteral("newMenu"), Kind::New},
        {QStringLiteral("show_target"), Kind::Target},
        {QStringLiteral("showTarget"), Kind::Target},
        {QStringLiteral("edit_cut"), Kind::Cut},
        {QStringLiteral("cut"), Kind::Cut},
        {QStringLiteral("edit_copy"), Kind::Copy},
        {QStringLiteral("copy"), Kind::Copy},
        {QStringLiteral("copy_location"), Kind::CopyPath},
        {QStringLiteral("edit_paste"), Kind::Paste},
        {QStringLiteral("paste"), Kind::Paste},
        {QStringLiteral("pasteto"), Kind::Paste},
        {QStringLiteral("renamefile"), Kind::Rename},
        {QStringLiteral("rename"), Kind::Rename},
        {QStringLiteral("duplicate"), Kind::Duplicate},
        {QStringLiteral("add_to_places"), Kind::Places},
        {QStringLiteral("movetotrash"), Kind::Delete},
        {QStringLiteral("trash"), Kind::Delete},
        {QStringLiteral("deletefile"), Kind::Delete},
        {QStringLiteral("del"), Kind::Delete},
        {QStringLiteral("remove"), Kind::Delete},
        {QStringLiteral("properties"), Kind::Properties},
        {QStringLiteral("open_terminal_here"), Kind::Terminal},
        {QStringLiteral("view_mode"), Kind::View},
        {QStringLiteral("sort"), Kind::Sort},
        {QStringLiteral("undo"), Kind::Undo},
        {QStringLiteral("restoreFromTrash"), Kind::Restore},
        {QStringLiteral("emptyTrash"), Kind::Restore},
    };
    if (action->isSeparator()) {
        return Kind::Separator;
    }
    if (const auto found = names.constFind(action->objectName()); found != names.cend()) {
        return *found;
    }
    if (action->inherits("DolphinRemoveAction") || action->inherits("RemoveAction")) {
        return Kind::Delete;
    }
    // KDE gives no name to these
    if (action->menu() && action->menu()->parent() && action->menu()->parent()->inherits("KNewFileMenu")) {
        return Kind::New;
    }
    const QString icon = action->icon().name();
    if (icon == QLatin1String("list-add") && action->menu()) {
        return Kind::New;
    }
    if (icon == QLatin1String("edit-paste")) {
        return Kind::Paste;
    }
    if (icon == QLatin1String("document-properties")) {
        return Kind::Properties;
    }
    return Kind::Other;
}

//! KIO offers these for the folder that is open, too: its color, packing it, its tags. They are in the folder's own menu, where it is clear what they change
bool isAboutTheFolderItself(const QAction *action)
{
    const QString icon = action->icon().name();
    return qobject_cast<const QWidgetAction *>(action) || icon == QLatin1String("archive-insert") || icon == QLatin1String("tag") || icon == QLatin1String("document-share");
}

bool isProgram(const KFileItem &item)
{
    return isWindowsProgram(item)
        || (!item.isDir() && !item.isDesktopFile() && item.isExecutable() && QMimeDatabase().mimeTypeForName(item.mimetype()).inherits(QStringLiteral("application/x-executable")));
}

//! what the start menu pins, and as what: a program is a tile with its name and its sign, everything else a file
struct Tile {
    QString agent, what;
};

QString programs()
{
    return QStringLiteral("org.kde.plasma.favorites.applications");
}

Tile tileOf(const KFileItem &item, const QString &path)
{
    if (path.isEmpty()) {
        return {};
    }
    if (!item.isDesktopFile()) {
        return item.isDir() || isProgram(item) ? Tile{QStringLiteral("org.kde.plasma.favorites.documents"), path} : Tile{};
    }
    const QFileInfo info(path);
    // the copy on the desktop has the file name of the entry in the start menu, and that one stays when the icon goes
    if (const KService::Ptr service = KService::serviceByStorageId(info.isSymLink() ? QFileInfo(info.symLinkTarget()).fileName() : info.fileName())) {
        return {programs(), QStringLiteral("applications:") + service->storageId()};
    }
    // the start menu and the bar refuse to start one that KDE would ask about. Once somebody has said yes to that question, it can be pinned
    if (!KDesktopFile(path).hasApplicationType() || !KDesktopFile::isAuthorizedDesktopFile(path)) {
        return {};
    }
    QUrl starter; // as the start menu writes it: with "%" and "#" in another form, its own "Unpin" does not find the tile
    starter.setScheme(QStringLiteral("applications"));
    starter.setPath(path);
    return {programs(), starter.toString()};
}

//! the start menu's list of what is pinned, which KDE's activity manager keeps
QDBusMessage pinned(const char *method, const Tile &tile)
{
    auto message = QDBusMessage::createMethodCall(QStringLiteral("org.kde.ActivityManager"), QStringLiteral("/ActivityManager/Resources/Linking"),
                                                  QStringLiteral("org.kde.ActivityManager.ResourcesLinking"), QLatin1String(method));
    message << tile.agent << tile.what << QStringLiteral(":global");
    return message;
}

//! runs in KDE's desktop, which alone knows what is pinned on its bars. EACH is done with W, the buttons of each bar, FIRST before and LAST after all of them
QDBusPendingCall onTheBars(const QString &first, const QString &each, const QString &last = QString())
{
    auto message = QDBusMessage::createMethodCall(QStringLiteral("org.kde.plasmashell"), QStringLiteral("/PlasmaShell"), QStringLiteral("org.kde.PlasmaShell"), QStringLiteral("evaluateScript"));
    message.setAutoStartService(false);
    message << first
            + QStringLiteral("for (const bar of panels()) for (const w of bar.widgets()) if (w.type == 'org.kde.plasma.icontasks' || w.type == 'org.kde.plasma.taskmanager') {"
                             " w.currentConfigGroup = ['General'];")
            + each + QStringLiteral("}") + last;
    return QDBusConnection::sessionBus().asyncCall(message, 2000);
}

//! what a bar shows whose buttons nobody has changed yet: its settings name none, and a list that we write takes the place of these
QJsonArray kdesButtons()
{
    QFile settings(QStandardPaths::locate(QStandardPaths::GenericDataLocation, QStringLiteral("plasma/plasmoids/org.kde.plasma.icontasks/contents/config/main.xml")));
    if (!settings.open(QIODevice::ReadOnly)) {
        return {};
    }
    static const QRegularExpression list(QStringLiteral("<entry name=\"launchers\"[^>]*>.*?<default>([^<]*)</default>"), QRegularExpression::DotMatchesEverythingOption);
    return QJsonArray::fromStringList(list.match(QString::fromUtf8(settings.readAll())).captured(1).split(QLatin1Char(','), Qt::SkipEmptyParts));
}

//! what belongs to one opening of a menu
class Entries : public QObject
{
public:
    Entries(const KFileItemListProperties &props, QObject *host, QObject *owner)
        : QObject(host ? host : owner)
        , m_items(props.items())
        , m_host(host)
        , m_window(qobject_cast<QWidget *>(host))
        , m_files(host && host->inherits("DolphinMainWindow"))
    {
        for (const KFileItem &item : m_items) {
            m_urls.append(item.mostLocalUrl());
        }
        m_path = m_urls.size() == 1 && m_urls.first().isLocalFile() ? m_urls.first().toLocalFile() : QString();
        m_drives = std::any_of(m_items.cbegin(), m_items.cend(), isDrive);
        m_folder = m_urls.first().isLocalFile() ? QFileInfo(m_urls.first().toLocalFile()).absolutePath() : QString();
    }

    QList<QAction *> all()
    {
        auto marker = new Marker(this, [this](QMenu *menu) {
            if (m_menu) {
                m_menu->disconnect(this); // KIO collects the entries in a menu of its own first
            }
            m_menu = menu;
            connect(menu, &QMenu::aboutToShow, this, &Entries::arrange, Qt::SingleShotConnection);
            connect(menu, &QObject::destroyed, this, &QObject::deleteLater);
        });
        // nobody has put it into a menu
        QTimer::singleShot(0, this, [this] {
            if (!m_menu) {
                deleteLater();
            }
        });
        m_marker = marker;
        m_sendTo = sendTo();
        m_shortcut = createShortcut();
        return {marker, m_sendTo, m_shortcut};
    }

private:
    QAction *entry(const char *icon, const QString &text, const std::function<void()> &run)
    {
        auto action = new QAction(QIcon::fromTheme(QLatin1String(icon)), text, this);
        connect(action, &QAction::triggered, this, run);
        return action;
    }

    // ---- what the entries do ----

    QAction *open()
    {
        return entry("document-open", word(Word::Open), [this] {
            const KFileItem &item = m_items.first();
            if (m_desktop) {
                QMetaObject::invokeMethod(m_host, "runSelected"); // what a double click does
            } else if (item.isDir()) {
                QMetaObject::invokeMethod(m_host, "changeUrl", Q_ARG(QUrl, item.targetUrl()));
            } else {
                auto job = new KIO::OpenUrlJob(item.targetUrl(), item.mimetype());
                job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, m_window));
                job->setShowOpenOrExecuteDialog(true);
                job->start();
            }
        });
    }

    QAction *createShortcut()
    {
        QAction *action = entry("insert-link", word(Word::CreateShortcut), [this] {
            makeShortcuts(m_urls, m_folder, m_window);
        });
        action->setVisible(!m_folder.isEmpty() && !m_drives && takesFiles(m_folder));
        return action;
    }

    QAction *sendTo()
    {
        auto menu = new QMenu(word(Word::SendTo));
        connect(this, &QObject::destroyed, menu, &QObject::deleteLater);
        menu->setIcon(QIcon::fromTheme(QStringLiteral("document-send")));
        // looking for drives costs time that only somebody pays who opens this list
        connect(menu, &QMenu::aboutToShow, this, [this, menu] { fillSendTo(menu); }, Qt::SingleShotConnection);
        return menu->menuAction();
    }

    void fillSendTo(QMenu *menu)
    {
        const QString desktop = QStandardPaths::writableLocation(QStandardPaths::DesktopLocation), documents = QStandardPaths::writableLocation(QStandardPaths::DocumentsLocation);
        const bool local = std::all_of(m_urls.cbegin(), m_urls.cend(), [](const QUrl &url) { return url.isLocalFile(); });
        if (!m_drives && takesFiles(desktop)) {
            menu->addAction(entry("user-desktop", word(Word::SendDesktop), [this, desktop] {
                makeShortcuts(m_urls, desktop, m_window, [](bool good) {
                    if (good) {
                        say(QStringLiteral("user-desktop"), word(Word::ShortcutMade));
                    }
                });
            }));
        }
        if (local && takesFiles(m_folder) && KService::serviceByDesktopName(QStringLiteral("org.kde.ark"))) {
            menu->addAction(entry("application-zip", word(Word::SendZip), [this] {
                QStringList words{QStringLiteral("--batch"), QStringLiteral("--changetofirstpath"), QStringLiteral("--add"), QStringLiteral("--autofilename"), QStringLiteral("zip")};
                for (const QUrl &url : std::as_const(m_urls)) {
                    words.append(url.toLocalFile());
                }
                auto job = new KIO::CommandLauncherJob(QStringLiteral("ark"), words);
                job->setDesktopName(QStringLiteral("org.kde.ark"));
                job->setWorkingDirectory(m_folder);
                job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, m_window));
                job->start();
            }));
        }
        const bool filesOnly = std::none_of(m_items.cbegin(), m_items.cend(), [](const KFileItem &item) { return item.isDir(); });
        if (local && filesOnly && !QDir(QStringLiteral("/sys/class/bluetooth")).isEmpty() && KService::serviceByDesktopName(QStringLiteral("org.kde.bluedevilsendfile"))) {
            menu->addAction(entry("network-bluetooth", word(Word::SendBluetooth), [this] {
                QStringList words;
                for (const QUrl &url : std::as_const(m_urls)) {
                    words << QStringLiteral("-f") << url.toLocalFile();
                }
                auto job = new KIO::CommandLauncherJob(QStringLiteral("bluedevil-sendfile"), words);
                job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, m_window));
                job->start();
            }));
        }
        if (takesFiles(documents) && QDir(documents) != QDir(m_folder) && QDir(documents) != QDir(m_path)) {
            menu->addAction(copyTo("folder-documents", QFileInfo(documents).fileName(), documents));
        }
        const auto devices = Solid::Device::listFromType(Solid::DeviceInterface::StorageAccess);
        for (Solid::Device device : devices) {
            const auto access = device.as<Solid::StorageAccess>();
            const Solid::Device parent = device.parent();
            const auto drive = parent.as<Solid::StorageDrive>();
            if (access && access->isAccessible() && drive && (drive->isRemovable() || drive->isHotpluggable()) && takesFiles(access->filePath()) && !(m_folder + QLatin1Char('/')).startsWith(access->filePath() + QLatin1Char('/'))) {
                const auto volume = device.as<Solid::StorageVolume>();
                const QString label = volume ? volume->label() : QString();         // the name that Files shows. displayName() leaves out the name that udev gives a drive without a label
                menu->addAction(copyTo("drive-removable-media-usb", label.isEmpty() ? device.displayName() : label, access->filePath()));
            }
        }
    }

    QAction *copyTo(const char *icon, const QString &name, const QString &folder)
    {
        return entry(icon, QString(name).replace(QLatin1Char('&'), QLatin1String("&&")), [this, name, folder] {
            KIO::CopyJob *job = KIO::copy(m_urls, QUrl::fromLocalFile(folder));
            KIO::FileUndoManager::self()->recordCopyJob(job);
            KJobWidgets::setWindow(job, m_window);
            job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, m_window));
            connect(job, &KJob::result, job, [name](KJob *finished) {
                if (!finished->error()) {
                    say(QStringLiteral("edit-copy"), word(Word::CopiedTo).replace(QLatin1String("%1"), name));
                }
            });
        });
    }

    QAction *copyPath()
    {
        return entry("edit-copy-path", word(Word::CopyPath), [this] {
            QStringList paths;
            for (const QUrl &url : std::as_const(m_urls)) {
                paths.append(url.toString(QUrl::PreferLocalFile));
            }
            auto data = new QMimeData;
            data->setText(paths.join(QLatin1Char('\n')));
            KSystemClipboard::instance()->setMimeData(data, QClipboard::Clipboard);
        });
    }

    QAction *pasteShortcut(const QString &folder)
    {
        QAction *action = entry("insert-link", word(Word::PasteShortcut), [this, folder] {
            if (const QMimeData *data = KSystemClipboard::instance()->mimeData(QClipboard::Clipboard)) {
                makeShortcuts(KUrlMimeData::urlsFromMimeData(data, KUrlMimeData::PreferLocalUrls), folder, m_window);
            }
        });
        const QMimeData *data = KSystemClipboard::instance()->mimeData(QClipboard::Clipboard);
        action->setEnabled(data && data->hasUrls() && takesFiles(folder));
        return action;
    }

    QAction *pin(const Tile &tile)
    {
        auto action = new QAction(QIcon::fromTheme(QStringLiteral("window-pin")), word(Word::Pin), this);
        connect(action, &QAction::triggered, this, [action, tile] {
            QDBusConnection::sessionBus().asyncCall(pinned(action->property("there").toBool() ? "UnlinkResourceFromActivity" : "LinkResourceToActivity", tile));
        });
        auto watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(pinned("IsResourceLinkedToActivity", tile), 1000), action);
        connect(watcher, &QDBusPendingCallWatcher::finished, action, [action](QDBusPendingCallWatcher *answer) {
            const QDBusPendingReply<bool> there = *answer;
            if (there.isValid() && there.value()) {
                action->setProperty("there", true);
                action->setText(word(Word::Unpin));
                action->setIcon(QIcon::fromTheme(QStringLiteral("window-unpin")));
            }
        });
        return action;
    }

    //! the same for the bar, for what is a program there. Dragging the icon to the bar does it too
    QAction *pinToBar(const QString &id)
    {
        auto action = new QAction(QIcon::fromTheme(QStringLiteral("window-pin")), word(Word::PinBar), this);
        auto watcher = new QDBusPendingCallWatcher(onTheBars(QStringLiteral("const all = [];"), QStringLiteral("all.push(w.configKeys.indexOf('launchers') < 0 ? null : [].concat(w.readConfig('launchers', [])));"), QStringLiteral("print(JSON.stringify(all));")), action);
        connect(watcher, &QDBusPendingCallWatcher::finished, action, [action, id](QDBusPendingCallWatcher *answer) {
            const QDBusPendingReply<QString> said = *answer;
            const QJsonArray bars = QJsonDocument::fromJson(said.isValid() ? said.value().toUtf8() : QByteArray()).array();
            QJsonArray with, without; // null for a bar that stays as it is
            bool there = false, possible = false;
            for (const QJsonValue &bar : bars) {
                const QJsonArray launchers = bar.isNull() ? kdesButtons() : bar.toArray();
                const bool known = !bar.isNull() || !launchers.isEmpty();
                QJsonArray rest;
                for (const QJsonValue &launcher : launchers) {
                    if (!isLauncherOf(launcher.toString(), id)) {
                        rest.append(launcher);
                    }
                }
                const bool here = rest.size() < launchers.size();
                there |= here;
                possible |= known;
                without.append(here ? QJsonValue(rest) : QJsonValue());
                rest.append(id);
                with.append(known ? QJsonValue(rest) : QJsonValue());
            }
            action->setEnabled(possible); // no bar has buttons
            if (there) {
                action->setText(word(Word::UnpinBar));
                action->setIcon(QIcon::fromTheme(QStringLiteral("window-unpin")));
            }
            connect(action, &QAction::triggered, action, [now = there ? without : with] {
                onTheBars(QStringLiteral("const now = %1; let n = 0;").arg(QString::fromUtf8(QJsonDocument(now).toJson(QJsonDocument::Compact))), QStringLiteral("const list = now[n++]; if (list) w.writeConfig('launchers', list);"));
            });
        });
        return action;
    }

    //! an entry of the program's own, with our word and our sign: the original also stands in the program's other menus
    QAction *instead(QAction *of, const char *icon, const QString &text)
    {
        QAction *action = entry(icon, text, [of = QPointer(of)] {
            if (of) {
                of->trigger();
            }
        });
        action->setEnabled(of->isEnabled());
        return action;
    }

    //! an action of Files that it leaves out of this menu. All of them belong to one collection, and Properties is one of them
    static QAction *besides(const QAction *known, const char *name, bool usable = true)
    {
        const auto action = known->parent() ? known->parent()->findChild<QAction *>(QLatin1String(name)) : nullptr;
        return action && (action->isEnabled() || !usable) ? action : nullptr;
    }

    // ---- the order ----

    void arrange()
    {
        if (!m_menu || (m_files && !m_menu->inherits("DolphinContextMenu"))) {
            return; // the button "More" of Files' selection mode shows the same entries in a menu without the others
        }
        QHash<Kind, QList<QAction *>> known;
        const QList<QAction *> actions = m_menu->actions();
        for (QAction *action : actions) {
            known[kindOf(action)].append(action);
        }
        const bool items = known.contains(Kind::Cut) && known.contains(Kind::Copy), space = !items && known.contains(Kind::New);
        if (!known.contains(Kind::Properties) || !(items || space)) {
            return;
        }
        if (!m_host && items) { // the desktop does not say that it is the one who asks, and its own entries do
            m_host = known[Kind::Cut].first()->parent();
            m_desktop = m_host && m_host->inherits("FolderModel");
        }
        if (!m_files && !m_desktop) {
            return;
        }

        // what KDE offers for a file that runs, or for several files of different kinds, stands right before the programs and has no name
        QAction *before = nullptr;
        const auto first = std::find_if(actions.cbegin(), actions.cend(), [](const QAction *a) { return kindOf(a) == Kind::Open || kindOf(a) == Kind::OpenWith; });
        if (first != actions.cend() && first != actions.cbegin() && kindOf(*std::prev(first)) == Kind::Other && (*std::prev(first))->isVisible() && !(*std::prev(first))->menu()) {
            before = *std::prev(first);
        }

        QList<QAction *> front, others;
        const QList<QAction *> unknown = known.value(Kind::Other);
        for (QAction *action : unknown) {
            if (action == m_marker || action == m_sendTo || action == m_shortcut || action == before) {
                continue;
            }
            if (action->isVisible() && (space ? isAboutTheFolderItself(action) : m_items.size() == 1 && isWindowsProgram(m_items.first()) && action->icon().name() == QLatin1String("utilities-terminal"))) {
                continue;
            }
            // a file that was searched for: "Open Path", and the same in a new tab and a new window
            if (items && m_files && action->objectName().isEmpty() && !action->menu()) {
                const QString icon = action->icon().name();
                if (icon == QLatin1String("document-open-folder")) {
                    known[Kind::Target] = {action};
                    continue;
                }
                if (icon == QLatin1String("tab-new") || icon == QLatin1String("window-new")) {
                    continue;
                }
            }
            (action == actions.first() ? front : others).append(action); // Files' own menu, when neither its bar nor its button is there
        }

        QList<QList<QAction *>> groups;
        QList<QAction *> least; // what a menu that is too tall for the screen can do without: each of them also has another place in Files
        if (items) {
            const bool one = m_items.size() == 1, folder = one && m_items.first().isDir();
            const QString target = m_path.isEmpty() || m_drives ? QString() : targetOf(m_path);
            QList<QAction *> opens;
            if (one && (folder || before || known.contains(Kind::Open) || m_items.first().isDesktopFile())) {
                opens.append(open());
            } else if (!one && (before || known.contains(Kind::Open))) {
                opens.append(instead(before ? before : known[Kind::Open].first(), "document-open", word(Word::Open)));
            }
            if (!opens.isEmpty()) {
                m_menu->setDefaultAction(nullptr);
            }
            opens += known[Kind::Place];
            if (one && before) {
                opens.append(before);
            }
            const bool own = m_desktop && QFileInfo::exists(target); // the desktop's own entry takes a link's relative path for a whole one
            if (!own && !known[Kind::Target].isEmpty() && known[Kind::Target].first()->isEnabled()) {
                opens.append(instead(known[Kind::Target].first(), "document-open-folder", word(Word::OpenLocation)));
            } else if (!target.isEmpty()) {
                opens.append(entry("document-open-folder", word(Word::OpenLocation), [target] { KIO::highlightInFileManager({QUrl::fromLocalFile(target)}); }));
            }
            // an icon of the desktop that starts a program is no text to edit
            if (!(m_desktop && one && m_items.first().isDesktopFile())) {
                opens += openWith(known[Kind::Open], known[Kind::OpenWith]);
            }
            QList<QAction *> pins;
            if (const Tile tile = one && !m_drives ? tileOf(m_items.first(), m_path) : Tile{}; !tile.what.isEmpty()) {
                pins.append(pin(tile));
                if (tile.agent == programs()) {
                    pins.append(pinToBar(tile.what.startsWith(QLatin1String("applications:/")) ? QUrl::fromLocalFile(m_path).toString(QUrl::FullyEncoded) : tile.what));
                }
            }
            pins += known[Kind::Places];
            const QList<QAction *> path = known.contains(Kind::CopyPath) ? known[Kind::CopyPath] : QList<QAction *>{copyPath()};
            const QList<QAction *> copies = known[Kind::Cut] + known[Kind::Copy] + path + known[Kind::Paste];
            least = known[Kind::Terminal] + known[Kind::New] + known[Kind::Places] + known[Kind::Place] + path;
            groups = {front, known[Kind::Restore], opens, pins + known[Kind::New] + known[Kind::Terminal], others, {m_sendTo}, copies, known[Kind::Duplicate] + QList<QAction *>{m_shortcut} + known[Kind::Delete] + known[Kind::Rename], known[Kind::Properties]};
        } else {
            const QAction *properties = known[Kind::Properties].first();
            QList<QAction *> views = known[Kind::Sort], pastes = known[Kind::Paste];
            for (QAction *view : std::as_const(known[Kind::View])) {
                auto action = new QAction(view->icon(), word(Word::View), this); // "Change View Mode" is what Files' other menus go on calling it
                action->setMenu(view->menu());
                connect(action, &QObject::destroyed, view, [view] {
                    view->setMenu(view->menu()); // the menu forgets whose it is together with ours, and the button in the bar would open it at each move of the mouse
                });
                views.prepend(action);
            }
            if (QAction *group = besides(properties, "group_by")) {
                views.append(group);
            }
            if (QAction *again = besides(properties, "view_redisplay")) {
                views.append(again);
            }
            if (QAction *paste = pastes.isEmpty() ? besides(properties, "edit_paste", false) : nullptr) {
                pastes.append(paste); // Files leaves it out when nothing was copied
            }
            pastes.append(pasteShortcut(m_path));
            if (QAction *undo = besides(properties, "edit_undo")) {
                pastes.append(undo);
            }
            groups = {front, views, pastes, known[Kind::New], known[Kind::Terminal] + openWith(known[Kind::Open], known[Kind::OpenWith]) + known[Kind::Places], others, known[Kind::Properties]};
        }

        for (QAction *action : actions) {
            m_menu->removeAction(action);
        }
        for (const QList<QAction *> &group : std::as_const(groups)) {
            const bool seen = std::any_of(group.cbegin(), group.cend(), [](const QAction *action) { return action->isVisible(); });
            if (seen && !m_menu->isEmpty()) {
                m_menu->addSeparator();
            }
            m_menu->addActions(group);
        }
        // KWin puts a menu that is taller than the room above the bar with its top over the edge, and Qt, which does not know of the bar, sees nothing to scroll
        const QScreen *screen = m_window ? m_window->screen() : QGuiApplication::screenAt(QCursor::pos());
        const int room = (screen ? screen : QGuiApplication::primaryScreen())->geometry().height() - 56; // TGOS's bar and a little air
        m_menu->ensurePolished();
        for (QAction *action : std::as_const(least)) {
            if (m_menu->sizeHint().height() <= room) {
                break;
            }
            m_menu->removeAction(action);
        }
    }

    //! all programs in one list, the one that "Open" takes first, as in Windows
    QList<QAction *> openWith(const QList<QAction *> &usual, QList<QAction *> rest)
    {
        if (usual.size() != 1 || rest.size() != 1) {
            return usual + rest;
        }
        QAction *program = usual.first();
        const KService::Ptr service = program->data().value<KService::Ptr>();
        if (!service) {
            return usual + rest;
        }
        program->setText(service->name().replace(QLatin1Char('&'), QLatin1String("&&")));
        QMenu *list = rest.first()->menu();
        if (list) {
            list->insertAction(list->actions().value(0), program);
        } else {
            QAction *browse = rest.first();
            list = new QMenu(i18ndc("kio6", "@title:menu", "&Open With"), m_menu);
            list->setIcon(browse->icon());
            browse->setText(i18ndc("kio6", "@action:inmenu Open With", "&Other Application…"));
            list->addAction(program);
            list->addSeparator();
            list->addAction(browse);
        }
        return {list->menuAction()};
    }

    const KFileItemList m_items;
    QList<QUrl> m_urls;
    QString m_path, m_folder; // of a single one; where they are
    QPointer<QObject> m_host;
    QWidget *const m_window;
    const bool m_files;
    bool m_desktop = false, m_drives = false;
    QPointer<QMenu> m_menu;
    QAction *m_marker = nullptr, *m_sendTo = nullptr, *m_shortcut = nullptr;
};
}
}

class TgosFileMenu : public KFileItemActionPluginV2
{
    Q_OBJECT

public:
    TgosFileMenu(QObject *parent, const QVariantList &)
        : KFileItemActionPluginV2(parent)
    {
    }

    QList<QAction *> actionsForParent(const KFileItemListProperties &props, QObject *parent, const QUrl &) override
    {
        return props.items().isEmpty() ? QList<QAction *>() : (new Tgos::Entries(props, parent, this))->all();
    }
};

K_PLUGIN_CLASS_WITH_JSON(TgosFileMenu, "items.json")

#include "items.moc"
