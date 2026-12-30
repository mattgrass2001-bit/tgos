#pragma once
#include "drm_object.h"
#include <memory>
#include <vector>
#include <cstring>
namespace KWin{ class DrmBlob{public: std::vector<uint8_t> d; static std::shared_ptr<DrmBlob> create(DrmGpu*,const void*p,size_t n){auto b=std::make_shared<DrmBlob>(); b->d.resize(n); memcpy(b->d.data(),p,n); return b;}};}
