// The page "Console Mode" in Settings (KDE's System Settings): a button that opens console mode, and the two switches of console mode's own settings.
//
// It keeps nothing itself. `tgos-console-settings` reads and writes both settings, with the same lines of Python as the page inside of console mode (tgos.console.facts), so each has one home and
// both pages show the same. When something else has changed one of them, the page asks again. No question holds the window up: every program runs beside it.
#include <KDirWatch>
#include <KPluginFactory>
#include <KQuickConfigModule>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QStandardPaths>
#include <QTimer>
#include <functional>

using namespace Qt::StringLiterals;

class ConsolePage : public KQuickConfigModule
{
    Q_OBJECT
    Q_PROPERTY(bool known READ known NOTIFY changed)            // the settings have been read
    Q_PROPERTY(bool start READ start NOTIFY changed)            // console mode opens after signing in
    Q_PROPERTY(bool button READ button NOTIFY changed)          // holding the center button opens it
    Q_PROPERTY(bool opening READ opening NOTIFY changed)
    Q_PROPERTY(bool failed READ failed NOTIFY changed)          // the last change, or reading them, didn't work

public:
    ConsolePage(QObject *parent, const KPluginMetaData &data)
        : KQuickConfigModule(parent, data)
    {
        setButtons(NoAdditionalButton);                         // a switch counts at once, as in console mode itself: there is nothing to apply
        m_soon.setSingleShot(true);
        m_soon.setInterval(200);
        connect(&m_soon, &QTimer::timeout, this, [this] { ask(); });
        // the folders in which both settings are: the list of what starts by itself, and what somebody has said about units
        const QString settings = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
        for (const QString &folder : {settings + "/autostart"_L1, settings + "/systemd/user"_L1}) {
            m_watch.addDir(folder);
        }
        for (const auto signal : {&KDirWatch::dirty, &KDirWatch::created, &KDirWatch::deleted}) {
            connect(&m_watch, signal, &m_soon, qOverload<>(&QTimer::start));
        }
        ask();
    }

    bool known() const { return m_known; }
    bool start() const { return m_start; }
    bool button() const { return m_button; }
    bool opening() const { return m_opening; }
    bool failed() const { return m_failed; }

    // As the start menu opens it: tgos-console asks the person's systemd, whose child console mode then is, and says so when it doesn't open
    Q_INVOKABLE void open()
    {
        if (m_opening) {
            return;
        }
        m_opening = true;
        Q_EMIT changed();
        run(u"/usr/bin/tgos-console"_s, {}, [this](bool, const QByteArray &) {
            m_opening = false;
            Q_EMIT changed();
        });
    }

    Q_INVOKABLE void set(const QString &what, bool on)
    {
        (what == "start"_L1 ? m_start : m_button) = on;         // the switch shows at once what was asked for, and goes back if it doesn't work
        m_failed = false;
        Q_EMIT changed();
        ask({what, on ? u"on"_s : u"off"_s});
    }

    Q_INVOKABLE void close()                                    // somebody has closed the message that something didn't work
    {
        m_failed = false;
        Q_EMIT changed();
    }

Q_SIGNALS:
    void changed();

private:
    void run(const QString &program, const QStringList &words, const std::function<void(bool, const QByteArray &)> &done)
    {
        auto *process = new QProcess(this);
        process->setProcessChannelMode(QProcess::ForwardedErrorChannel);
        connect(process, &QProcess::finished, this, [process, done](int code, QProcess::ExitStatus how) {
            process->deleteLater();
            done(how == QProcess::NormalExit && code == 0, process->readAllStandardOutput());
        });
        connect(process, &QProcess::errorOccurred, this, [process, done](QProcess::ProcessError what) {
            if (what == QProcess::FailedToStart) {              // the others end with finished()
                process->deleteLater();
                done(false, {});
            }
        });
        process->start(program, words, QIODevice::ReadOnly);
    }

    void ask(const QStringList &change = {})
    {
        const int turn = ++m_turn;
        run(u"/usr/libexec/tgos/tgos-console-settings"_s, change, [this, turn, change](bool worked, const QByteArray &said) {
            m_failed = !worked || (m_failed && change.isEmpty());
            if (turn == m_turn) {                               // else somebody has pressed a switch meanwhile, and that answer counts
                const QJsonObject now = QJsonDocument::fromJson(said).object();
                m_known = now["start"_L1].isBool() && now["button"_L1].isBool();
                m_start = now["start"_L1].toBool();
                m_button = now["button"_L1].toBool();
            }
            Q_EMIT changed();
        });
    }

    KDirWatch m_watch;
    QTimer m_soon;
    int m_turn = 0;
    bool m_known = false, m_start = false, m_button = false, m_opening = false, m_failed = false;
};

K_PLUGIN_CLASS_WITH_JSON(ConsolePage, "page.json")

#include "page.moc"
