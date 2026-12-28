// A C program that uses libdiameter (built from diameter-c) on a corpus file.
//   ctest verify <corpus.bin>                   print "<command> <fingerprint>" per message, as the other harnesses do
//   ctest bench  <corpus.bin> [secs=2] [runs=5] time an empty call, single decodes and batch decodes
// A corpus holds messages as [u32 big-endian length][message].
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "diameter.h"

enum { HDR = 9, REC = 6 };
enum { K_UNKNOWN = 0, K_GROUPED = 1, K_UTF8 = 2, K_U32 = 3, K_OCTETS = 7 };

static uint64_t now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

static uint8_t *read_file(const char *path, size_t *len) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); exit(1); }
    fseek(f, 0, SEEK_END);
    *len = (size_t)ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *b = malloc(*len);
    if (fread(b, 1, *len, f) != *len) { perror("read"); exit(1); }
    fclose(f);
    return b;
}

static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }

// FNV-1a (32 bit) over the same canonical stream as the Node, Go and Blood harnesses.
static uint32_t h;
static void fb(uint8_t b) { h = (h ^ b) * 16777619u; }
static void fu32(uint32_t v) { fb(v >> 24); fb(v >> 16); fb(v >> 8); fb(v); }

static uint32_t fingerprint(const uint8_t *in, const uint32_t *blk) {
    h = 2166136261u;
    fu32(blk[3]); fu32(blk[4]); fu32(blk[5]); fu32(blk[6]);
    uint32_t n = blk[8];
    const uint32_t *r = blk + HDR;
    uint32_t open[64];
    int depth = 0;
    for (uint32_t i = 0; i < n; i++, r += REC) {
        while (depth > 0 && open[depth - 1] == i) { fb(178); depth--; }
        uint32_t kind = r[5] >> 8;
        if (kind == K_UNKNOWN) { fb(162); continue; }
        fb(161); fu32(r[1]); fu32(r[0]);
        if (kind == K_GROUPED) { fb(177); open[depth++] = r[4]; }
        else if (kind == K_U32) fu32(be32(in + r[2]));
        else if (kind == K_UTF8 || kind == K_OCTETS) {
            fu32(r[3]);
            for (uint32_t k = 0; k < r[3]; k++) fb(in[r[2] + k]);
        }
    }
    while (depth > 0) { fb(178); depth--; }
    return h;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: ctest verify|bench <corpus.bin> [secs] [runs]\n"); return 2; }
    size_t len;
    uint8_t *data = read_file(argv[2], &len);
    // Index the messages.
    size_t cap = 1 << 16, n = 0;
    size_t *off = malloc(cap * sizeof *off), *mlen = malloc(cap * sizeof *mlen);
    for (size_t at = 0; at + 4 <= len;) {
        uint32_t l = be32(data + at);
        if (n == cap) { cap *= 2; off = realloc(off, cap * sizeof *off); mlen = realloc(mlen, cap * sizeof *mlen); }
        off[n] = at + 4; mlen[n] = l; n++;
        at += 4 + l;
    }
    size_t table_words = len / 4 * 3 + n * 16 + 4096;   // generous: 6 words per 8+ bytes of AVP, plus headers
    uint32_t *table = malloc(table_words * sizeof *table);

    if (strcmp(argv[1], "verify") == 0) {
        // One batch call, then walk the blocks.
        int64_t w = diam_decode_batch(data, len, table, table_words);
        if (w < 0) { fprintf(stderr, "batch failed: %lld\n", (long long)w); return 1; }
        size_t at = 0;
        for (size_t i = 0; i < n; i++) {
            const uint32_t *blk = table + at;
            if ((int32_t)blk[0] != 0) { printf("ERROR\n"); }
            else printf("%u %u\n", blk[3], fingerprint(data, blk));
            at += HDR + (size_t)blk[8] * REC;
        }
        return 0;
    }

    double secs = argc > 3 ? atof(argv[3]) : 2.0;
    int runs = argc > 4 ? atoi(argv[4]) : 5;
    uint64_t sink = 0;
    double r_noop[16], r_single[16], r_batch[16];
    if (runs > 16) runs = 16;
    for (int run = -1; run < runs; run++) {   // run -1 warms up
        uint64_t t0, el;
        uint64_t count;
        // 1. An empty call.
        t0 = now_ns(); count = 0;
        do { for (int k = 0; k < 10000; k++) sink += diam_noop(count + k); count += 10000; el = now_ns() - t0; } while (el < (uint64_t)(secs * 0.25e9));
        double noop = (double)el / (double)count;
        // 2. One call per message.
        t0 = now_ns(); count = 0;
        do { for (size_t i = 0; i < n; i++) sink += (uint64_t)diam_decode(data + off[i], mlen[i], table, table_words); count += n; el = now_ns() - t0; } while (el < (uint64_t)(secs * 1e9));
        double single = (double)el / (double)count;
        // 3. One call for the whole corpus.
        t0 = now_ns(); count = 0;
        do { sink += (uint64_t)diam_decode_batch(data, len, table, table_words); count += n; el = now_ns() - t0; } while (el < (uint64_t)(secs * 1e9));
        double batch = (double)el / (double)count;
        if (run >= 0) { r_noop[run] = noop; r_single[run] = single; r_batch[run] = batch; }
    }
    // medians
    for (int pass = 0; pass < 3; pass++) {
        double *a = pass == 0 ? r_noop : pass == 1 ? r_single : r_batch;
        for (int i = 0; i < runs; i++) for (int j = i + 1; j < runs; j++) if (a[j] < a[i]) { double t = a[i]; a[i] = a[j]; a[j] = t; }
    }
    printf("{\"impl\":\"blood-diameter-c\",\"file\":\"%s\",\"messages\":%zu,\"avgBytes\":%zu,\"emptyCallNs\":%.1f,\"singleDecodeNsPerMsg\":%.0f,\"batchDecodeNsPerMsg\":%.0f,\"runs\":%d,\"sink\":%llu}\n",
           argv[2], n, len / n, r_noop[runs / 2], r_single[runs / 2], r_batch[runs / 2], runs, (unsigned long long)(sink % 10));
    return 0;
}
