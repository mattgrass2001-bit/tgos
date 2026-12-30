/* Drives sparse binds through RADV on Mesa's no-op amdgpu drm-shim.
 * usage: sparse <pApplicationName> [scenario ...]   scenarios: gfx sparse empty
 * No GPU work runs. What counts is which ioctls the driver issues (see $SHIM_LOG). */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan.h>
#define OK(x) do { VkResult r_ = (x); if (r_ != VK_SUCCESS) { printf("%s -> %d\n", #x, r_); exit(3); } } while (0)
static VkDevice dev; static VkPhysicalDevice pd; static VkPhysicalDeviceMemoryProperties mp;
static VkSemaphore tl(void) {
   VkSemaphoreTypeCreateInfo t = {VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO, NULL, VK_SEMAPHORE_TYPE_TIMELINE, 0};
   VkSemaphoreCreateInfo c = {VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, &t}; VkSemaphore s; OK(vkCreateSemaphore(dev, &c, NULL, &s)); return s; }
static VkDeviceMemory alloc(VkDeviceSize sz, uint32_t bits) {
   uint32_t i; for (i = 0; i < mp.memoryTypeCount; i++) if ((bits >> i & 1) && (mp.memoryTypes[i].propertyFlags & 1)) break;
   VkMemoryAllocateInfo a = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, sz, i}; VkDeviceMemory m; OK(vkAllocateMemory(dev, &a, NULL, &m)); return m; }
static VkResult bind(VkQueue q, VkBuffer b, VkImage im, VkDeviceMemory m, VkSemaphore w, uint64_t wv, VkSemaphore s, uint64_t sv, int what) {
   const VkDeviceSize P = 65536;
   VkSparseMemoryBind bb[] = {
      {0, P, m, 0, 0}, {P, P, m, P, 0},        /* contiguous: one range */
      {4 * P, P, m, 8 * P, 0},                 /* separate range */
      {8 * P, 20 << 20, VK_NULL_HANDLE, 0, 0}, /* NULL range over more than two null-PRT chunks */
   };
   VkSparseBufferMemoryBindInfo bi = {b, 4, bb};
   VkSparseImageMemoryBind ib[] = {
      {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0}, {0, 0, 0}, {128, 128, 1}, m, 16 * P, 0},
      {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0}, {256, 128, 0}, {256, 256, 1}, m, 20 * P, 0}, /* two rows */
      {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0}, {512, 512, 0}, {128, 128, 1}, VK_NULL_HANDLE, 0, 0},
   };
   VkSparseImageMemoryBindInfo ii = {im, 3, ib};
   VkTimelineSemaphoreSubmitInfo t = {VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO, NULL, 1, &wv, 1, &sv};
   VkBindSparseInfo info = {VK_STRUCTURE_TYPE_BIND_SPARSE_INFO, &t, 1, &w, what ? 1 : 0, &bi, 0, NULL, what ? 1 : 0, &ii, 1, &s};
   return vkQueueBindSparse(q, 1, &info, VK_NULL_HANDLE);
}
int main(int argc, char **argv) {
   setvbuf(stdout, NULL, _IONBF, 0);
   VkApplicationInfo app = {VK_STRUCTURE_TYPE_APPLICATION_INFO, NULL, argv[1], 1, "vkd3d", 1, VK_API_VERSION_1_3};
   VkInstanceCreateInfo ic = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, NULL, 0, &app}; VkInstance in; OK(vkCreateInstance(&ic, NULL, &in));
   uint32_t n = 1; VkResult e = vkEnumeratePhysicalDevices(in, &n, &pd); if (e < 0 || !n) { printf("no device\n"); return 2; }
   VkPhysicalDeviceProperties pp; vkGetPhysicalDeviceProperties(pd, &pp); vkGetPhysicalDeviceMemoryProperties(pd, &mp);
   VkQueueFamilyProperties qf[16]; n = 16; vkGetPhysicalDeviceQueueFamilyProperties(pd, &n, qf);
   int only = -1; for (uint32_t i = 0; i < n; i++) if (qf[i].queueFlags == VK_QUEUE_SPARSE_BINDING_BIT) only = i;
   printf("%s, family 0 flags %x, sparse-only family %d\n", pp.deviceName, qf[0].queueFlags, only);
   float pr = 1; VkDeviceQueueCreateInfo qc[2] = {{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, NULL, 0, 0, 1, &pr}, {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, NULL, 0, only, 1, &pr}};
   VkPhysicalDeviceVulkan12Features f12 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, NULL}; f12.timelineSemaphore = 1;
   VkPhysicalDeviceFeatures f = {0}; f.sparseBinding = f.sparseResidencyBuffer = f.sparseResidencyImage2D = 1;
   VkDeviceCreateInfo dc = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, &f12, 0, only >= 0 ? 2 : 1, qc, 0, NULL, 0, NULL, &f}; OK(vkCreateDevice(pd, &dc, NULL, &dev));
   VkQueue gq, sq = NULL; vkGetDeviceQueue(dev, 0, 0, &gq); if (only >= 0) vkGetDeviceQueue(dev, only, 0, &sq);
   VkBufferCreateInfo bc = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 3, 32 << 20, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT}; VkBuffer b; OK(vkCreateBuffer(dev, &bc, NULL, &b));
   VkImageCreateInfo mc = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, NULL, 3, VK_IMAGE_TYPE_2D, VK_FORMAT_R8G8B8A8_UNORM, {1024, 1024, 1}, 1, 1, 1, 0, VK_IMAGE_USAGE_SAMPLED_BIT}; VkImage im; OK(vkCreateImage(dev, &mc, NULL, &im));
   VkMemoryRequirements mr, mi; vkGetBufferMemoryRequirements(dev, b, &mr); vkGetImageMemoryRequirements(dev, im, &mi);
   VkDeviceMemory m = alloc(4 << 20, mr.memoryTypeBits & mi.memoryTypeBits); VkSemaphore w = tl(), s = tl();
   uint64_t v = 0;
   for (int a = 2; a < argc; a++) {
      VkQueue q = strstr(argv[a], "sparse") ? sq : gq; VkResult r = VK_SUCCESS; FILE *lf = getenv("SHIM_LOG") ? fopen(getenv("SHIM_LOG"), "a") : NULL;
      if (lf) { fprintf(lf, "== %s\n", argv[a]); fclose(lf); }
      ++v; r = bind(q, b, im, m, w, v, s, v, !strstr(argv[a], "empty"));
      /* The shim's waits return at once, so a wait on a queue with a submit thread would free objects
       * that the thread still uses. Give that thread time instead. */
      VkResult r2 = q == gq ? vkQueueWaitIdle(q) : VK_SUCCESS; usleep(200000); printf("%s: vkQueueBindSparse %d%s%d\n", argv[a], r, q == gq ? ", vkQueueWaitIdle " : ", not waited ", r2);
   }
   VkDeviceMemory m2 = alloc(1 << 20, mr.memoryTypeBits);
   usleep(200000); vkFreeMemory(dev, m2, NULL); vkDestroyBuffer(dev, b, NULL); vkDestroyImage(dev, im, NULL); vkFreeMemory(dev, m, NULL);
   vkDestroySemaphore(dev, w, NULL); vkDestroySemaphore(dev, s, NULL); vkDestroyDevice(dev, NULL); vkDestroyInstance(in, NULL); return 0;
}
