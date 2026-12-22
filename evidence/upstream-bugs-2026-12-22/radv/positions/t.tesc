#version 460
layout(constant_id=0) const int K=0; layout(vertices=3) out; layout(location=0) in vec4 q[]; layout(location=0) out vec4 r[];
void main(){ r[gl_InvocationID]=q[gl_InvocationID]*K; gl_out[gl_InvocationID].gl_Position=gl_in[gl_InvocationID].gl_Position; gl_TessLevelOuter[0]=2; gl_TessLevelOuter[1]=2; gl_TessLevelOuter[2]=2; gl_TessLevelInner[0]=K; }
