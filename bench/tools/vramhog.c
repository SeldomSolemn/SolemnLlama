// vramhog <MiB> <seconds>: holds that much VRAM on the discrete GPU, then exits. For testing VRAM pressure only.
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char ** argv) {
    if (argc < 3) { fprintf(stderr, "usage: vramhog <MiB> <seconds>\n"); return 2; }
    int mib = atoi(argv[1]), secs = atoi(argv[2]);
    VkApplicationInfo ai = { VK_STRUCTURE_TYPE_APPLICATION_INFO }; ai.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo ici = { VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO }; ici.pApplicationInfo = &ai;
    VkInstance inst; if (vkCreateInstance(&ici, NULL, &inst) != VK_SUCCESS) { fprintf(stderr, "no instance\n"); return 1; }
    uint32_t n = 8; VkPhysicalDevice pds[8]; vkEnumeratePhysicalDevices(inst, &n, pds);
    VkPhysicalDevice pd = VK_NULL_HANDLE;
    for (uint32_t i = 0; i < n; i++) { VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pds[i], &p); if (p.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) { pd = pds[i]; printf("device: %s\n", p.deviceName); break; } }
    if (!pd) { fprintf(stderr, "no discrete GPU\n"); return 1; }
    float prio = 1.0f; VkDeviceQueueCreateInfo qi = { VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO }; qi.queueFamilyIndex = 0; qi.queueCount = 1; qi.pQueuePriorities = &prio;
    VkDeviceCreateInfo di = { VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO }; di.queueCreateInfoCount = 1; di.pQueueCreateInfos = &qi;
    VkDevice dev; if (vkCreateDevice(pd, &di, NULL, &dev) != VK_SUCCESS) { fprintf(stderr, "no device\n"); return 1; }
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    int type = -1;
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++) {
        VkMemoryPropertyFlags f = mp.memoryTypes[i].propertyFlags;
        if ((f & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT) && (f & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT) && (mp.memoryHeaps[mp.memoryTypes[i].heapIndex].flags & VK_MEMORY_HEAP_DEVICE_LOCAL_BIT)) { type = (int) i; break; }
    }
    if (type < 0) { fprintf(stderr, "no host-visible device-local memory type\n"); return 1; }
    int got = 0;
    for (; got + 64 <= mib; got += 64) {
        VkMemoryAllocateInfo mi = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO }; mi.allocationSize = 64ull << 20; mi.memoryTypeIndex = (uint32_t) type;
        VkDeviceMemory mem; void * p;
        if (vkAllocateMemory(dev, &mi, NULL, &mem) != VK_SUCCESS || vkMapMemory(dev, mem, 0, VK_WHOLE_SIZE, 0, &p) != VK_SUCCESS) break;
        memset(p, 1, 64u << 20);
    }
    printf("holding %d MiB for %d s\n", got, secs); fflush(stdout);
    sleep(secs);
    return 0;
}
