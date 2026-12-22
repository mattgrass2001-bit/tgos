/* A game's second start after it once ran out of graphics memory (Mesa issue 17329).
 * cacherepro graphics|compute|object COUNT: creates COUNT different pipelines (or shader objects) and prints how each creation ended.
 * It does not draw: Mesa's stand-in for the kernel driver runs nothing. The shaders are SPIR-V files from glslangValidator in $SPV. */
#define _GNU_SOURCE
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static unsigned cur; static const char *what;
static void segv(int s){ char b[99]; int n = snprintf(b, 99, "%s %u: SIGNAL %d\n", what, cur, s); (void)!write(1, b, n); usleep(getenv("WAIT_US") ? atoi(getenv("WAIT_US")) : 2000000); _exit(128 + s); } /* the wait: a crash handler, in which Mesa's disk cache thread goes on writing */
static void say(unsigned a, unsigned b, VkResult r, int null){ printf("%s %u to %u: %s%s\n", what, a, b, r == VK_SUCCESS ? "VK_SUCCESS" : r == VK_ERROR_OUT_OF_DEVICE_MEMORY ? "VK_ERROR_OUT_OF_DEVICE_MEMORY" : "another error", null ? ", no handle" : ""); }
static uint32_t *load(const char *n, size_t *sz){ char p[500]; snprintf(p, 500, "%s/%s.spv", getenv("SPV"), n); FILE *f = fopen(p, "rb"); if (!f) { perror(p); exit(2); }
  uint32_t *b = malloc(1<<20); *sz = fread(b, 1, 1<<20, f); fclose(f); return b; }
#define OK(x) do { VkResult r_ = (x); if (r_) { printf("%s = %d\n", #x, r_); return 2; } } while (0)
int main(int c, char **v){
  setvbuf(stdout, 0, _IONBF, 0); if (!getenv("NO_HANDLER")) { signal(SIGSEGV, segv); signal(SIGABRT, segv); } what = v[1]; unsigned count = atoi(v[2]);
  VkInstance in; VkApplicationInfo ai = { VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_3 };
  OK(vkCreateInstance(&(VkInstanceCreateInfo){ VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &ai }, 0, &in));
  uint32_t n = 1; VkPhysicalDevice pd; vkEnumeratePhysicalDevices(in, &n, &pd); if (!n) { puts("no device"); return 2; }
  VkPhysicalDeviceShaderObjectFeaturesEXT so = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_OBJECT_FEATURES_EXT, .shaderObject = 1 };
  VkPhysicalDeviceVulkan12Features f12 = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, &so, .bufferDeviceAddress = 1 };
  VkPhysicalDeviceVulkan13Features f13 = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES, &f12, .dynamicRendering = 1 };
  VkPhysicalDeviceFeatures2 f2 = { VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, &f13 }; f2.features.geometryShader = 1;
  float q = 1; VkDeviceQueueCreateInfo qi = { VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &q };
  const char *ex[] = { "VK_EXT_shader_object" }; VkDevice d;
  OK(vkCreateDevice(pd, &(VkDeviceCreateInfo){ VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, &f2, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi, .enabledExtensionCount = 1, .ppEnabledExtensionNames = ex }, 0, &d));
  VkPipelineLayout l; OK(vkCreatePipelineLayout(d, &(VkPipelineLayoutCreateInfo){ VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO }, 0, &l));
  size_t sz[4]; const char *nm[4] = { "v", "f", "g", "c" }; uint32_t *code[4]; VkShaderModule m[4];
  for (int i = 0; i < 4; i++) { code[i] = load(nm[i], &sz[i]); OK(vkCreateShaderModule(d, &(VkShaderModuleCreateInfo){ VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = sz[i], .pCode = code[i] }, 0, &m[i])); }
  PFN_vkCreateShadersEXT cs = (void *)vkGetDeviceProcAddr(d, "vkCreateShadersEXT");
  int linked = getenv("LINKED") != 0, gs = getenv("GS") != 0, lnull = 0; VkResult last = 12345; unsigned from = 0;
  VkPipeline *ps = calloc(count + 1, sizeof *ps); VkShaderEXT *os = calloc(3 * count + 3, sizeof *os);
  void (*full)(void) = dlsym(RTLD_DEFAULT, "memory_full_from_now_on"); if (full) full(); /* in fullmem.so */
  for (cur = 0; cur < count; cur++) {
    VkSpecializationMapEntry me = { 0, 0, 4 }; VkSpecializationInfo si = { 1, &me, 4, &cur }; VkResult r; int null = 0;
    if (!strcmp(what, "graphics")) {
      VkPipelineShaderStageCreateInfo st[3] = { { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, 0, 0, VK_SHADER_STAGE_VERTEX_BIT, m[0], "main", &si }, { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, 0, 0, VK_SHADER_STAGE_FRAGMENT_BIT, m[1], "main", &si },
        { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, 0, 0, VK_SHADER_STAGE_GEOMETRY_BIT, m[2], "main", &si } };
      VkViewport vp = { 0, 0, 64, 64, 0, 1 }; VkRect2D sc = { { 0, 0 }, { 64, 64 } }; VkFormat fm = VK_FORMAT_R8G8B8A8_UNORM;
      VkPipelineRenderingCreateInfo ri = { VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO, .colorAttachmentCount = 1, .pColorAttachmentFormats = &fm };
      VkPipelineVertexInputStateCreateInfo vi = { VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO }; VkPipelineInputAssemblyStateCreateInfo ia = { VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST };
      VkPipelineViewportStateCreateInfo vs = { VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .pViewports = &vp, .scissorCount = 1, .pScissors = &sc };
      VkPipelineRasterizationStateCreateInfo rs = { VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .lineWidth = 1 }; VkPipelineMultisampleStateCreateInfo ms = { VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = 1 };
      VkPipelineColorBlendAttachmentState at = { .colorWriteMask = 15 }; VkPipelineColorBlendStateCreateInfo cb = { VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1, .pAttachments = &at };
      VkPipeline p = 0; r = vkCreateGraphicsPipelines(d, 0, 1, &(VkGraphicsPipelineCreateInfo){ VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, &ri, .stageCount = gs ? 3 : 2, .pStages = st, .pVertexInputState = &vi, .pInputAssemblyState = &ia, .pViewportState = &vs, .pRasterizationState = &rs, .pMultisampleState = &ms, .pColorBlendState = &cb, .layout = l }, 0, &p); null = !p; ps[cur] = p;
    } else if (!strcmp(what, "compute")) {
      VkPipeline p = 0; r = vkCreateComputePipelines(d, 0, 1, &(VkComputePipelineCreateInfo){ VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO, .stage = { VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, 0, 0, VK_SHADER_STAGE_COMPUTE_BIT, m[3], "main", &si }, .layout = l }, 0, &p); null = !p; ps[cur] = p;
    } else {
      VkShaderCreateFlagsEXT fl = linked ? VK_SHADER_CREATE_LINK_STAGE_BIT_EXT : 0;
      VkShaderCreateInfoEXT ci[3] = { { VK_STRUCTURE_TYPE_SHADER_CREATE_INFO_EXT, 0, fl, VK_SHADER_STAGE_VERTEX_BIT, VK_SHADER_STAGE_FRAGMENT_BIT, VK_SHADER_CODE_TYPE_SPIRV_EXT, sz[0], code[0], "main", 0, 0, 0, 0, &si },
        { VK_STRUCTURE_TYPE_SHADER_CREATE_INFO_EXT, 0, fl, VK_SHADER_STAGE_FRAGMENT_BIT, 0, VK_SHADER_CODE_TYPE_SPIRV_EXT, sz[1], code[1], "main", 0, 0, 0, 0, &si },
        { VK_STRUCTURE_TYPE_SHADER_CREATE_INFO_EXT, 0, 0, VK_SHADER_STAGE_COMPUTE_BIT, 0, VK_SHADER_CODE_TYPE_SPIRV_EXT, sz[3], code[3], "main", 0, 0, 0, 0, &si } };
      VkShaderEXT s[3] = { 0 }; r = cs(d, 3, ci, 0, s); null = !s[0] || !s[1] || !s[2]; memcpy(os + 3 * cur, s, sizeof s);
    }
    if (r != last || null != lnull) { if (cur) say(from, cur - 1, last, lnull); from = cur; last = r; lnull = null; }
  }
  say(from, cur - 1, last, lnull);
  PFN_vkDestroyShaderEXT ds = (void *)vkGetDeviceProcAddr(d, "vkDestroyShaderEXT");
  for (unsigned i = 0; i < count; i++) { vkDestroyPipeline(d, ps[i], 0); for (int j = 0; j < 3; j++) ds(d, os[3 * i + j], 0); }
  for (int i = 0; i < 4; i++) { vkDestroyShaderModule(d, m[i], 0); free(code[i]); }
  vkDestroyPipelineLayout(d, l, 0); free(ps); free(os);
  if (getenv("PLANT_LEAK")) { char *volatile x = malloc(123); x = 0; (void)x; } /* does the leak check work? */
  vkDestroyDevice(d, 0); vkDestroyInstance(in, 0); /* Mesa writes the rest of its disk cache here */
  return 0; }
