#pragma once
#include <QLoggingCategory>
#include <QVector3D>
#include <QMatrix4x4>
Q_DECLARE_LOGGING_CATEGORY(KWIN_DRM)
Q_DECLARE_LOGGING_CATEGORY(KWIN_CORE)
#include <QDebug>
#include <optional>
inline QDebug operator<<(QDebug d,const std::optional<double>&o){ if(o) d<<*o; else d<<"nullopt"; return d; }
