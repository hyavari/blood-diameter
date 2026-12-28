// A C program that uses libdiameter (built from diameter-c) on a corpus file.
//   ctest verify <corpus.bin>                   print "<command> <fingerprint>" per message, as the other harnesses do
//   ctest roundtrip <corpus.bin>                decode every message, encode it again, count identical bytes
//   ctest fuzz   <corpus.bin> [iterations]      hand diam_encode random changes of real blocks and diam_decode random cuts of real
//                                               messages; nothing may crash, and every answer must be a documented one
//   ctest bench  <corpus.bin> [secs=2] [runs=5] time an empty call, single decodes, batch decodes and encodes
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
        if (at + 4 + (size_t)l > len) { fprintf(stderr, "%s: message %zu runs past the end of the file\n", argv[2], n); return 1; }
        if (n == cap) { cap *= 2; off = realloc(off, cap * sizeof *off); mlen = realloc(mlen, cap * sizeof *mlen); }
        off[n] = at + 4; mlen[n] = l; n++;
        at += 4 + l;
    }
    if (n == 0) { fprintf(stderr, "%s: no messages\n", argv[2]); return 1; }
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

    if (strcmp(argv[1], "roundtrip") == 0) {
        int64_t w = diam_decode_batch(data, len, table, table_words);
        if (w < 0) { fprintf(stderr, "batch failed: %lld\n", (long long)w); return 1; }
        uint8_t *out = malloc(1 << 24);
        size_t at = 0, same = 0;
        for (size_t i = 0; i < n; i++) {
            int64_t k = diam_encode(data, len, table + at, (size_t)(w - (int64_t)at), out, 1 << 24);
            if (k == (int64_t)mlen[i] && memcmp(out, data + off[i], mlen[i]) == 0) same++;
            at += HDR + (size_t)table[at + 8] * REC;
        }
        printf("{\"impl\":\"blood-diameter-c\",\"file\":\"%s\",\"messages\":%zu,\"identical\":%zu}\n", argv[2], n, same);
        return 0;
    }

    if (strcmp(argv[1], "fuzz") == 0) {
        long iters = argc > 3 ? atol(argv[3]) : 200000;
        uint64_t rng = 0x9E3779B97F4A7C15ull;
#define NEXT() (rng ^= rng << 13, rng ^= rng >> 7, rng ^= rng << 17, rng)
        int64_t w = diam_decode_batch(data, len, table, table_words);
        if (w < 0) { fprintf(stderr, "batch failed: %lld\n", (long long)w); return 1; }
        size_t *blocks = malloc(n * sizeof *blocks);
        size_t at = 0;
        for (size_t i = 0; i < n; i++) { blocks[i] = at; at += HDR + (size_t)table[at + 8] * REC; }
        uint8_t *out = malloc(1 << 20);
        uint32_t *tmp = malloc(table_words * sizeof *tmp);
        uint8_t *cut = malloc(len + 16);
        long counts[4] = {0, 0, 0, 0}, bad = 0;   // encoded, -6/-7, -9, decode refused
        static const uint32_t odd[] = {0, 1, 2, 3, 4, 5, 6, 8, 16, 255, 256, 65535, 65536, 0x7fffffffu, 0x80000000u, 0xfffffffeu, 0xffffffffu};
        for (long it = 0; it < iters; it++) {
            size_t b = (size_t)(NEXT() % n);
            size_t words = HDR + (size_t)table[blocks[b] + 8] * REC;
            memcpy(tmp, table + blocks[b], words * sizeof *tmp);
            int edits = 1 + (int)(NEXT() % 4);
            for (int e = 0; e < edits; e++) {
                size_t k = (size_t)(NEXT() % words);
                tmp[k] = (NEXT() & 1) ? odd[NEXT() % (sizeof odd / sizeof *odd)] : (uint32_t)NEXT();
            }
            size_t blen = (NEXT() % 8 == 0) ? (size_t)(NEXT() % (words + 2)) : words;
            size_t olen = (NEXT() % 8 == 0) ? (size_t)(NEXT() % 64) : (1u << 20);
            int64_t r = diam_encode(data, len, tmp, blen, out, olen);
            if (r >= 20) counts[0]++;
            else if (r == -6 || r == -7) counts[1]++;
            else if (r == -9) counts[2]++;
            else { bad++; fprintf(stderr, "unexpected answer %lld\n", (long long)r); }
            // And a random cut of a real message through diam_decode.
            size_t m = (size_t)(NEXT() % n);
            size_t cl = (size_t)(NEXT() % (mlen[m] + 1));
            memcpy(cut, data + off[m], cl);
            for (int e = (int)(NEXT() % 3); e > 0 && cl > 0; e--) { size_t pos = (size_t)(NEXT() % cl); cut[pos] = (uint8_t)NEXT(); }
            r = diam_decode(cut, cl, tmp, table_words);
            if (r < 0 || (int32_t)tmp[0] > 0) { bad++; fprintf(stderr, "unexpected decode answer %lld\n", (long long)r); }
            else if ((int32_t)tmp[0] != 0) counts[3]++;
        }
        printf("{\"impl\":\"blood-diameter-c\",\"file\":\"%s\",\"iterations\":%ld,\"encoded\":%ld,\"tooBigOrSmall\":%ld,\"refusedTable\":%ld,\"decodeRefused\":%ld,\"unexpected\":%ld}\n",
               argv[2], iters, counts[0], counts[1], counts[2], counts[3], bad);
        return bad != 0;
    }
    if (strcmp(argv[1], "robust") == 0) {
        // Every message of a malformed corpus, one call each.
        long ok = 0, refused = 0;
        for (size_t i = 0; i < n; i++) {
            int64_t r = diam_decode(data + off[i], mlen[i], table, table_words);
            if (r < 0) { fprintf(stderr, "diam_decode answered %lld\n", (long long)r); return 1; }
            if ((int32_t)table[0] == 0) ok++; else refused++;
        }
        printf("{\"impl\":\"blood-diameter-c\",\"file\":\"%s\",\"messages\":%zu,\"accepted\":%ld,\"refused\":%ld}\n", argv[2], n, ok, refused);
        return 0;
    }

    double secs = argc > 3 ? atof(argv[3]) : 2.0;
    int runs = argc > 4 ? atoi(argv[4]) : 5;
    uint64_t sink = 0;
    double r_noop[16], r_single[16], r_batch[16], r_enc[16];
    uint8_t *encbuf = malloc(1 << 24);
    size_t *blk = malloc(n * sizeof *blk);
    if (runs > 16) runs = 16;
    if (runs < 1) runs = 1;
    for (int run = -1; run < runs; run++) {   // run -1 warms up
        uint64_t t0, el;
        uint64_t count;
        // 1. An empty call.
        t0 = now_ns(); count = 0;
        do { for (int k = 0; k < 10000; k++) sink += diam_noop(count + k); count += 10000; el = now_ns() - t0; } while (el < (uint64_t)(secs * 0.25e9));
        double noop = (double)el / (double)count;
        // 2. One call per message.
        t0 = now_ns(); count = 0;
        do { for (size_t i = 0; i < n; i++) { int64_t r = diam_decode(data + off[i], mlen[i], table, table_words); if (r < 0) { fprintf(stderr, "diam_decode failed: %lld\n", (long long)r); return 1; } sink += (uint64_t)r; } count += n; el = now_ns() - t0; } while (el < (uint64_t)(secs * 1e9));
        double single = (double)el / (double)count;
        // 3. One call for the whole corpus.
        t0 = now_ns(); count = 0;
        do { int64_t r = diam_decode_batch(data, len, table, table_words); if (r < 0) { fprintf(stderr, "diam_decode_batch failed: %lld\n", (long long)r); return 1; } sink += (uint64_t)r; count += n; el = now_ns() - t0; } while (el < (uint64_t)(secs * 1e9));
        double batch = (double)el / (double)count;
        // 4. Encode every decoded block again, one call per message (the table was filled by the batch call above).
        int64_t w = diam_decode_batch(data, len, table, table_words);
        size_t at = 0;
        for (size_t i = 0; i < n; i++) { blk[i] = at; at += HDR + (size_t)table[at + 8] * REC; }
        t0 = now_ns(); count = 0;
        do { for (size_t i = 0; i < n; i++) { int64_t r = diam_encode(data, len, table + blk[i], (size_t)w - blk[i], encbuf, 1 << 24); if (r < 0) { fprintf(stderr, "diam_encode failed: %lld\n", (long long)r); return 1; } sink += (uint64_t)r; } count += n; el = now_ns() - t0; } while (el < (uint64_t)(secs * 1e9));
        double enc = (double)el / (double)count;
        if (run >= 0) { r_noop[run] = noop; r_single[run] = single; r_batch[run] = batch; r_enc[run] = enc; }
    }
    // medians
    for (int pass = 0; pass < 4; pass++) {
        double *a = pass == 0 ? r_noop : pass == 1 ? r_single : pass == 2 ? r_batch : r_enc;
        for (int i = 0; i < runs; i++) for (int j = i + 1; j < runs; j++) if (a[j] < a[i]) { double t = a[i]; a[i] = a[j]; a[j] = t; }
    }
    printf("{\"impl\":\"blood-diameter-c\",\"file\":\"%s\",\"messages\":%zu,\"avgBytes\":%zu,\"emptyCallNs\":%.1f,\"singleDecodeNsPerMsg\":%.0f,\"batchDecodeNsPerMsg\":%.0f,\"encodeNsPerMsg\":%.0f,\"runs\":%d,\"sink\":%llu}\n",
           argv[2], n, len / n, r_noop[runs / 2], r_single[runs / 2], r_batch[runs / 2], r_enc[runs / 2], runs, (unsigned long long)(sink % 10));
    return 0;
}
