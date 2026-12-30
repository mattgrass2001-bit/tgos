#pragma once
#include <QByteArray>
#include <QList>
#include <map>
#include <cstdint>
#include <string>
#include <QDebug>
#define KWIN_DRM_STUB
namespace KWin { class DrmGpu{}; class DrmObject{public: DrmGpu*gpu()const{return nullptr;}};
class DrmProperty{public: std::string n; DrmProperty(std::string s):n(s){} DrmObject*drmObject()const{static DrmObject o;return &o;}};
template<typename E> class DrmEnumProperty:public DrmProperty{public: uint64_t mask; DrmEnumProperty(std::string s,uint64_t m):DrmProperty(s),mask(m){} bool hasEnum(E e)const{return mask>>uint64_t(e)&1;}};}
