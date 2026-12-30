#pragma once
#include <QDebug>
#include <optional>
#define Q_UNREACHABLE_RETURN(...) do{Q_UNREACHABLE(); return __VA_ARGS__;}while(0)
inline QDebug operator<<(QDebug d,const std::optional<double>&o){return o? d<<*o : d<<"none";}
