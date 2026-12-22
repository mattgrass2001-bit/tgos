#version 460
layout(constant_id=0) const int K=0; layout(location=0) in vec4 p; layout(location=0) out vec4 q;
void main(){ gl_Position=p+vec4(K); q=p*K; }
