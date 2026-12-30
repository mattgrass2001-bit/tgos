#pragma once
#include "drm_blob.h"
namespace KWin{ class DrmAtomicCommit{public: std::map<std::string,uint64_t> v; std::map<std::string,std::shared_ptr<DrmBlob>> b; DrmAtomicCommit(DrmGpu*){} DrmGpu*gpu(){return nullptr;}
void addProperty(const DrmProperty&p,uint64_t x){v[p.n]=x;} template<class E>void addEnum(const DrmEnumProperty<E>&p,E e){v[p.n]=uint64_t(e);} void addBlob(const DrmProperty&p,std::shared_ptr<DrmBlob> x){b[p.n]=x;} void merge(DrmAtomicCommit*o){v=o->v;b=o->b;}};}
