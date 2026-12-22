#version 460
layout(constant_id=0) const int K=0; layout(triangles) in; layout(location=0) in vec4 r[]; layout(location=0) out vec4 q;
void main(){ q=r[0]*gl_TessCoord.x+r[1]*K; gl_Position=gl_in[0].gl_Position*gl_TessCoord.x+gl_in[1].gl_Position; }
