#version 460
layout(constant_id = 0) const int K = 0;
void main() { gl_Position = vec4(gl_VertexIndex * 0.01 * K, K + 0.5, 0, 1); }
