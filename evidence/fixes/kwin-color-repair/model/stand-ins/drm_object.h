#pragma once
#include "../../shim/common.h"
#include <deque>
#include <drm.h>
#include <drm_mode.h>
namespace KWin {
class DrmGpu { };
class DrmObject;
struct DrmBlob { std::vector<uint8_t> data;
  static std::shared_ptr<DrmBlob> create(DrmGpu*, const void*d, size_t s){auto b=std::make_shared<DrmBlob>(); b->data.assign((const uint8_t*)d,(const uint8_t*)d+s); return b;} };
class DrmPropertyList {};
class DrmProperty { public:
  DrmProperty(DrmObject*o=nullptr,const QByteArray&n={}):obj(o),name(n){}
  uint64_t value() const {return v;} bool isValid() const {return valid;} void update(DrmPropertyList&){}
  DrmObject* drmObject() const {return obj;}
  DrmObject*obj; QByteArray name; uint64_t v=0; bool valid=true; };
template<typename T> class DrmEnumProperty : public DrmProperty { public:
  DrmEnumProperty(DrmObject*o=nullptr,const QByteArray&n={},QList<QByteArray> ={}):DrmProperty(o,n){}
  std::vector<T> have; bool hasEnum(T t) const { for(auto h:have) if(h==t) return true; return false; }
  T enumValue() const {return T(v);} bool hasEnumForValue(uint64_t) const {return true;} };
class DrmObject { public: DrmObject(DrmGpu*g=nullptr,uint32_t=0,uint32_t=0):m(g){} virtual ~DrmObject()=default; DrmGpu*gpu() const {return m;}
  virtual void disable(class DrmAtomicCommit*){} virtual bool updateProperties(){return true;} DrmPropertyList queryProperties(){return {};} DrmGpu*m; };
class DrmAtomicCommit { public: DrmAtomicCommit(DrmGpu*g):m(g){}
  DrmGpu* gpu() const {return m;}
  void addProperty(const DrmProperty&p,uint64_t v){props[&p]=v;}
  template<typename T> void addEnum(const DrmEnumProperty<T>&p,T v){props[&p]=uint64_t(v);}
  void addBlob(const DrmProperty&p,std::shared_ptr<DrmBlob> b){blobs[&p]=b;}
  void merge(DrmAtomicCommit*o){for(auto&[k,v]:o->props)props[k]=v;for(auto&[k,v]:o->blobs)blobs[k]=v;}
  std::map<const DrmProperty*,uint64_t> props; std::map<const DrmProperty*,std::shared_ptr<DrmBlob>> blobs; DrmGpu*m; };
}
