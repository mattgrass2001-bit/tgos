#version 460
layout(constant_id=0) const int K=0; layout(location=0) in vec4 q; layout(location=0) out vec4 o;
void main(){ o=q*K; }
