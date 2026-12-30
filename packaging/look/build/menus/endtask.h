// "End Task" in the menu of a program on the bar (D-583, D-624): files/usr/libexec/tgos/end-task does it, and this is what somebody sees of it.
#pragma once

#include <QList>
#include <QObject>
#include <QPointer>
#include <QProcess>
#include <QString>
#include <QWindow>

namespace Tgos
{
enum class Word;
}

class EndTask : public QObject
{
    Q_OBJECT

public:
    //! NAME is the program behind PROCESSES, BAR the window that was clicked. It deletes itself when it is through
    EndTask(const QList<int> &processes, const QString &name, QWindow *bar, QObject *parent);
    ~EndTask() override;

    //! whether PROCESS is one of a program with a window, and not of the desktop's own or of the system. end-task asks the same before it ends anything
    static bool can(int process);

    //! nothing of the OTHERS, which have windows too
    void start(const QList<int> &others);
    //! somebody has pressed it once more, and it is still at it
    void again();
    QList<int> processes() const;

Q_SIGNALS:
    //! the kernel still holds a process, and its window is in the way
    void held();

private:
    void read();
    void askForPassword(const QStringList &processes);
    void tellToEnd(const QStringList &processes);
    static void nextQuestion();
    void tell(Tgos::Word which, int milliseconds);
    void leave();

    QProcess m_helper;
    QList<int> m_processes;
    QString m_name;
    QPointer<QWindow> m_bar;
    int m_told = -1; // the word that is on the screen
    uint m_notice = 0;
    int m_open = 0; // notices without an answer yet
    bool m_asks = false; // it has the turn, and its question is not open yet
    bool m_over = false;
    bool m_done = false;
};
