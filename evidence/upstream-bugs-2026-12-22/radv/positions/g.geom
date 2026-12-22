#version 460
layout(constant_id=0) const int K=0; layout(triangles) in; layout(triangle_strip,max_vertices=3) out; layout(location=0) in vec4 q[]; layout(location=0) out vec4 s;
void main(){ for(int i=0;i<3;i++){ s=q[i]; gl_Position=gl_in[i].gl_Position+vec4(K); EmitVertex(); } EndPrimitive(); }
