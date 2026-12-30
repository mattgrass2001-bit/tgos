// The module org.tgos.menus: what the right-click menus of the desktop, the start button, the start menu and the bar cannot do in QML.
#include "endtask.h"
#include "shortcut.h"
#include "words.h"

#include <KApplicationTrader>
#include <KDesktopFile>
#include <KIO/ApplicationLauncherJob>
#include <KIO/JobUiDelegateFactory>
#include <KIO/OpenUrlJob>
#include <KJobUiDelegate>
#include <KService>
#include <KSystemClipboard>
#include <KUrlMimeData>

#include <QAction>
#include <QFile>
#include <QMenu>
#include <QMetaEnum>
#include <QMimeData>
#include <QQmlExtensionPlugin>
#include <QStandardPaths>
#include <QVariantMap>
#include <QWindow>
#include <qqml.h>

#include <algorithm>

//! the folder behind desktop:/, which has no path of its own
static QString pathOf(const QUrl &folder)
{
    return folder.scheme() == QLatin1String("desktop") ? QStandardPaths::writableLocation(QStandardPaths::DesktopLocation) + folder.path() : folder.toLocalFile();
}

class TgosMenus : public QObject
{
    Q_OBJECT

public:
    using QObject::QObject;

    //! a word of words.cpp in the language of the system, by its name there
    Q_INVOKABLE QString word(const QString &name) const
    {
        bool known = false;
        const int value = QMetaEnum::fromType<Tgos::Word>().keyToValue(name.toLatin1().constData(), &known);
        return known ? Tgos::word(Tgos::Word(value)) : QString();
    }

    //! KDE's list "Sort By", taken out of the menu that it is in: Windows has it beside View and not below it
    Q_INVOKABLE QAction *takeSortBy(QObject *from) const
    {
        const auto menu = qobject_cast<QMenu *>(from);
        const QList<QAction *> actions = menu ? menu->actions() : QList<QAction *>();
        for (QAction *action : actions) {
            if (action->menu() && action->icon().name() == QLatin1String("view-sort")) {
                menu->removeAction(action);
                return action;
            }
        }
        return nullptr;
    }

    Q_INVOKABLE void add(QObject *to, QAction *action) const
    {
        if (const auto menu = qobject_cast<QMenu *>(to)) {
            menu->addSeparator();
            menu->addAction(action);
        }
    }

    //! whether files were copied, so that "Paste Shortcut" has something to do in FOLDER
    Q_INVOKABLE bool canPaste(const QUrl &folder) const
    {
        const QMimeData *data = KSystemClipboard::instance()->mimeData(QClipboard::Clipboard);
        return data && data->hasUrls() && Tgos::takesFiles(pathOf(folder));
    }

    Q_INVOKABLE void pasteShortcut(const QUrl &folder) const
    {
        if (canPaste(folder)) {
            Tgos::makeShortcuts(KUrlMimeData::urlsFromMimeData(KSystemClipboard::instance()->mimeData(QClipboard::Clipboard), KUrlMimeData::PreferLocalUrls), pathOf(folder), nullptr);
        }
    }

    //! whether somebody installed it, and it can go: a program of the system stays
    Q_INVOKABLE bool removable(const QString &id) const
    {
        const KService::Ptr service = entry(id);
        return service && service->entryPath().contains(QLatin1String("/flatpak/exports/"));
    }

    //! false where the start menu's ID names no program
    Q_INVOKABLE bool programShortcut(const QString &id) const
    {
        const KService::Ptr service = entry(id);
        if (service) {
            // a file that somebody pinned is in no menu of programs, and may come from anywhere
            Tgos::makeProgramShortcut(service->entryPath(), !service->menuId().isEmpty() || KDesktopFile::isAuthorizedDesktopFile(service->entryPath()), made);
        }
        return service;
    }

    Q_INVOKABLE bool isLauncherOf(const QString &launcher, const QString &id) const
    {
        return Tgos::isLauncherOf(launcher, id);
    }

    //! a game of the start menu, as recent-games describes it: its name, what opens it, its picture
    Q_INVOKABLE void gameShortcut(const QVariantMap &game) const
    {
        Tgos::makeGameShortcut(game.value(QStringLiteral("name")).toString(), game.value(QStringLiteral("open")).toString(), QUrl(game.value(QStringLiteral("picture")).toString()).toLocalFile(), made);
    }

    //! an installed program by the name of its entry: what it is called in this language, and its sign. Nothing when it is not there
    Q_INVOKABLE QVariantMap program(const QString &id) const
    {
        const KService::Ptr service = KService::serviceByDesktopName(id);
        return service && service->isValid() ? QVariantMap{{QStringLiteral("name"), service->name()}, {QStringLiteral("icon"), service->icon()}} : QVariantMap();
    }

    Q_INVOKABLE void start(const QString &id) const
    {
        if (const KService::Ptr service = KService::serviceByDesktopName(id)) {
            auto job = new KIO::ApplicationLauncherJob(service);
            job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, nullptr));
            job->start();
        }
    }

    //! whether "End Task" has something to end in PROCESS
    Q_INVOKABLE bool canEnd(int process) const
    {
        return EndTask::can(process);
    }

    //! ends the program NAME at once: all that belongs to the PROCESSES of its windows, and nothing of the OTHERS, which have windows too. BAR is the window that was clicked
    Q_INVOKABLE void endTask(const QList<int> &processes, const QList<int> &others, const QString &name, QWindow *bar)
    {
        for (EndTask *at : std::as_const(m_ending)) {
            if (std::any_of(processes.cbegin(), processes.cend(), [at](int process) { return at->processes().contains(process); })) {
                at->again();
                return;
            }
        }
        auto task = new EndTask(processes, name, bar, this);
        m_ending << task;
        connect(task, &EndTask::held, this, [this, processes] { Q_EMIT held(processes); });
        connect(task, &QObject::destroyed, this, [this, task] { m_ending.removeOne(task); });
        task->start(others);
    }

    Q_INVOKABLE void openFolder(const QString &path) const
    {
        auto job = new KIO::OpenUrlJob(QUrl::fromLocalFile(path), QStringLiteral("inode/directory"));
        job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, nullptr));
        job->start();
    }

Q_SIGNALS:
    //! "End Task" has ended these, but the kernel still holds one of them: its window is in the way
    void held(const QList<int> &processes);

private:
    QList<EndTask *> m_ending;

    //! by the start menu's own name for it: "applications:org.kde.dolphin.desktop", "applications:/a/file.desktop", or the browser, whichever it is
    static KService::Ptr entry(const QString &id)
    {
        if (id == QLatin1String("preferred://browser")) {
            return KApplicationTrader::preferredService(QStringLiteral("x-scheme-handler/https"));
        }
        const QUrl url(id);
        return url.path().endsWith(QLatin1String(".desktop")) && !url.hasQuery() ? KService::serviceByStorageId(url.path()) : KService::Ptr();
    }

    //! the answer to a press whose result may be behind a window
    static void made(bool good)
    {
        if (good) {
            Tgos::say(QStringLiteral("user-desktop"), Tgos::word(Tgos::Word::ShortcutMade));
        }
    }
};

class TgosMenusPlugin : public QQmlExtensionPlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)

public:
    void registerTypes(const char *uri) override
    {
        qmlRegisterType<TgosMenus>(uri, 1, 0, "Menus");
    }
};

#include "menus.moc"
