// vbench: time of one llama_decode over N new tokens with logits for every token (what a draft check costs),
// at a given context depth. Each measurement decodes tokens[P..P+N) and then removes them again.
//   vbench <model.gguf> <text file> <n_ctx> <prefix tokens P> <reps> <N,N,...> [n_batch] [n_ubatch]
// Prints one line per N: median / min / max ms. Also prints an FNV hash of the argmax tokens of the last pass per N.
#include "llama.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

static double now_ms() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

int main(int argc, char ** argv) {
    if (argc < 7) { fprintf(stderr, "usage: vbench model text n_ctx P reps N,N,... [n_batch] [n_ubatch]\n"); return 2; }
    const char * model_path = argv[1];
    std::ifstream f(argv[2]); std::stringstream ss; ss << f.rdbuf(); std::string text = ss.str();
    int n_ctx = atoi(argv[3]); int P = atoi(argv[4]); int reps = atoi(argv[5]);
    std::vector<int> Ns; { std::stringstream s(argv[6]); std::string t; while (std::getline(s, t, ',')) Ns.push_back(atoi(t.c_str())); }
    int n_batch = argc > 7 ? atoi(argv[7]) : 2048; int n_ubatch = argc > 8 ? atoi(argv[8]) : 512;

    llama_backend_init();
    llama_model_params mp = llama_model_default_params(); mp.n_gpu_layers = 999;
    llama_model * model = llama_model_load_from_file(model_path, mp);
    if (!model) return 1;
    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = n_ctx; cp.n_batch = n_batch; cp.n_ubatch = n_ubatch; cp.type_k = GGML_TYPE_Q8_0; cp.type_v = GGML_TYPE_Q8_0;
    if (const char * kv = getenv("VBENCH_KV")) { cp.type_k = cp.type_v = (ggml_type) atoi(kv); }   // VBENCH_KV=145: q3_kv (patches 0005-0011)
    cp.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED; cp.no_perf = true; cp.n_threads = 8; cp.n_threads_batch = 8;
    llama_context * ctx = llama_init_from_model(model, cp);
    if (!ctx) return 1;
    const llama_vocab * vocab = llama_model_get_vocab(model);
    std::vector<llama_token> toks(text.size() + 16);
    int nt = llama_tokenize(vocab, text.data(), (int) text.size(), toks.data(), (int) toks.size(), true, false);
    if (nt < P + 600) { fprintf(stderr, "text too short: %d tokens\n", nt); return 1; }
    toks.resize(nt);
    const int n_vocab = llama_vocab_n_tokens(vocab);
    llama_memory_t mem = llama_get_memory(ctx);

    llama_batch batch = llama_batch_init(std::max(n_batch, 1024), 0, 1);
    auto fill = [&](int p0, int n, bool all_logits) {
        batch.n_tokens = n;
        for (int i = 0; i < n; i++) {
            batch.token[i] = toks[p0 + i]; batch.pos[i] = p0 + i; batch.n_seq_id[i] = 1; batch.seq_id[i][0] = 0;
            batch.logits[i] = all_logits || i == n - 1;
        }
    };
    double t0 = now_ms();
    for (int p = 0; p < P; p += n_batch) {
        int n = std::min(n_batch, P - p); fill(p, n, false);
        if (llama_decode(ctx, batch) != 0) { fprintf(stderr, "prefix decode failed\n"); return 1; }
    }
    llama_synchronize(ctx);
    if (P > 0) printf("prefix %d tokens in %.0f ms (%.0f tok/s)\n", P, now_ms() - t0, P / (now_ms() - t0) * 1000);

    for (int N : Ns) {
        std::vector<double> ms; unsigned long long h = 1469598103934665603ULL;
        for (int r = 0; r < reps + 2; r++) {
            fill(P, N, true);
            double a = now_ms();
            if (llama_decode(ctx, batch) != 0) { fprintf(stderr, "decode failed N=%d\n", N); return 1; }
            llama_synchronize(ctx);
            const float * lg = llama_get_logits_ith(ctx, N - 1);
            double b = now_ms();
            if (r >= 2) ms.push_back(b - a);   // the first two passes build and capture the graph
            if (r == reps + 1) {
                FILE * dump = nullptr;   // VBENCH_DUMP=<prefix>: write the logits of this pass to <prefix>.N<N>.bin (N x n_vocab float32)
                if (const char * d = getenv("VBENCH_DUMP")) { dump = fopen((std::string(d) + ".N" + std::to_string(N) + ".bin").c_str(), "wb"); }
                for (int i = 0; i < N; i++) {
                    const float * l = llama_get_logits_ith(ctx, i);
                    if (dump) fwrite(l, sizeof(float), n_vocab, dump);
                    int best = 0; for (int v = 1; v < n_vocab; v++) if (l[v] > l[best]) best = v;
                    h = (h ^ (unsigned long long) best) * 1099511628211ULL;
                }
                if (dump) fclose(dump);
            }
            (void) lg;
            if (!llama_memory_seq_rm(mem, 0, P, -1)) { fprintf(stderr, "seq_rm failed\n"); return 1; }
        }
        std::sort(ms.begin(), ms.end());
        printf("N=%3d  median %7.2f ms  min %7.2f  max %7.2f  per-token %6.2f ms  argmax-hash %016llx\n", N, ms[ms.size() / 2], ms.front(), ms.back(), ms[ms.size() / 2] / N, h);
        fflush(stdout);
    }
    llama_batch_free(batch); llama_free(ctx); llama_model_free(model); llama_backend_free();
    return 0;
}
