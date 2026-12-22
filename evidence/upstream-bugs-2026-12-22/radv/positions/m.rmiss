#version 460
#extension GL_EXT_ray_tracing : require
layout(constant_id=0) const int K=0; layout(location=0) rayPayloadInEXT vec4 p;
void main(){ p=vec4(K); }
