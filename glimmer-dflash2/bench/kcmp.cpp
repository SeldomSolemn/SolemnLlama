// kcmp: one MUL_MAT of a random Q3_K matrix (m rows, k columns) with n random f32 columns on Vulkan0; writes the m x n
// results as float32. Run it with and without the strip kernel (GGML_VK_Q3K_STRIP=0,0,0,0,0,0,0,0 turns it off) and
// compare the files: both kernels compute the same integer dot products, so the results may differ only by float rounding.
//   kcmp <m> <k> <n> <out file> [seed]
#include "ggml.h"
#include "ggml-backend.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>

int main(int argc, char ** argv) {
    if (argc < 5) { fprintf(stderr, "usage: kcmp m k n out [seed]\n"); return 2; }
    const int64_t m = atoll(argv[1]), k = atoll(argv[2]), n = atoll(argv[3]);
    const unsigned seed = argc > 5 ? atoi(argv[5]) : 1;
    ggml_backend_load_all();
    ggml_backend_t backend = ggml_backend_init_by_name("Vulkan0", nullptr);
    if (!backend) { fprintf(stderr, "no Vulkan0\n"); return 1; }
    ggml_init_params ip = { ggml_tensor_overhead() * 16 + ggml_graph_overhead(), nullptr, true };
    ggml_context * ctx = ggml_init(ip);
    ggml_tensor * a = ggml_new_tensor_2d(ctx, GGML_TYPE_Q3_K, k, m);
    ggml_tensor * b = ggml_new_tensor_2d(ctx, GGML_TYPE_F32, k, n);
    ggml_tensor * out = ggml_mul_mat(ctx, a, b);
    ggml_cgraph * gf = ggml_new_graph(ctx);
    ggml_build_forward_expand(gf, out);
    ggml_backend_buffer_t buf = ggml_backend_alloc_ctx_tensors(ctx, backend);
    if (!buf) { fprintf(stderr, "alloc failed\n"); return 1; }
    std::mt19937 rng(seed); std::normal_distribution<float> nd(0.0f, 1.0f);
    std::vector<float> fa(m * k), fb(k * n);
    for (auto & v : fa) v = nd(rng) * 0.05f;
    for (auto & v : fb) v = nd(rng);
    std::vector<uint8_t> qa(ggml_nbytes(a));
    ggml_quantize_chunk(GGML_TYPE_Q3_K, fa.data(), qa.data(), 0, m, k, nullptr);
    ggml_backend_tensor_set(a, qa.data(), 0, qa.size());
    ggml_backend_tensor_set(b, fb.data(), 0, ggml_nbytes(b));
    if (ggml_backend_graph_compute(backend, gf) != GGML_STATUS_SUCCESS) { fprintf(stderr, "compute failed\n"); return 1; }
    std::vector<float> res(m * n);
    ggml_backend_tensor_get(out, res.data(), 0, ggml_nbytes(out));
    FILE * f = fopen(argv[4], "wb"); fwrite(res.data(), sizeof(float), res.size(), f); fclose(f);
    double s = 0; for (float v : res) s += (double) v * v;
    printf("m=%lld k=%lld n=%lld rms %.4f\n", (long long) m, (long long) k, (long long) n, sqrt(s / res.size()));
    return 0;
}
