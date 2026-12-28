# Node spike: blood-diameter through koffi

A spike, not a package. It calls the C library (`diameter-c`) from Node with [koffi](https://koffi.dev/) and compares it
with the `diameter` npm package (0.10.2). Nothing here is published, and it needs a `libdiameter` built for your OS and CPU.

```sh
blood build diameter_c --emit cdylib --emit-header diameter.h -o libdiameter.dylib   # .so on Linux
npm install
LIBDIAMETER=$PWD/libdiameter.dylib node verify.js ../bench/corpus/ula.bin   # same lines as bench/node/verify.js
LIBDIAMETER=$PWD/libdiameter.dylib node bench.js ../bench/corpus/ula.bin 1 3
LIBDIAMETER=$PWD/libdiameter.dylib node crash-test.js
LIBDIAMETER=$PWD/libdiameter.dylib node encode-test.js ../bench/corpus/ula.bin   # round trip and build
```

`index.js` also encodes: `d.encode(msg)` writes a decoded message back out, and `d.builder(command, appId, flags, hop, e2e)` builds a message from scratch (`.text`, `.u32`, `.bytes`, `.beginGroup`, `.endGroup`, `.finish()`), with the library doing lengths, padding and nesting. `encode-test.js` checks that every message of a corpus encodes back to identical bytes, and that a built message with a group is read the same way by the C library and by the `diameter` npm package.

`index.js` gives a lazy view of each message: nothing is copied out of the input and no per-AVP objects are built.
`msg.find(264)` finds a record in a shared `Uint32Array` the library filled, and `msg.str(i)` reads the string from the
input `Buffer` only when asked.

## Results

Apple M2, Node 24, koffi 2.9.2, nanoseconds per message, median of 3 runs of 1 s. "Fields" means the program also reads
Origin-Host, Origin-Realm and (when present) Session-Id as strings. An empty koffi call costs about 72 ns.

| Messages | npm package + fields | koffi, one call per message + fields | koffi, 100 per call + fields | koffi, whole set per call + fields |
|---|---|---|---|---|
| CER | 1,714 | 605 | 296 | 261 |
| DWR | 412 | 516 | 196 | 163 |
| S6a ULR | 1,961 | 673 | 348 | 288 |
| S6a ULA, 3 APNs | 11,509 | 974 | 677 | 637 |
| S6a ULA, 30 APNs | 78,812 | 4,335 | 3,164 | 3,342 |
| Gx CCR | 2,669 | 685 | 369 | 362 |
| 64 KB of unknown AVPs | 116,497,240 | 19,044 | 19,270 | 17,920 |

- One call per message is 3 to 12 times faster than the npm package on messages of 300 bytes or more, and slower on the
  smallest (DWR, 112 bytes): the fixed cost of a koffi call outweighs the saved decoding.
- Batching removes that cost. At 100 messages per call every row is faster than the npm package, by 2 to 25 times.
- Reading fields costs 150 to 300 ns per message here, almost all of it creating JavaScript strings.
- `crash-test.js`: the message that stops the npm package (964 bytes, an AVP of length 0) returns "bad AVP", and a corpus of
  2,599 malformed messages is decoded without a failure, in 2.2 ms in one call.

### Linux (arm64)

The same program on Ubuntu 26.04 in a 2-core virtual machine on the same Mac, Node 22.22, koffi 2.9.2, nanoseconds per message, median of 3 runs of 1 s. An empty koffi call costs about 90 ns there.

| Messages | npm package + fields | koffi, one call per message + fields | koffi, 100 per call + fields | koffi, whole set per call + fields |
|---|---|---|---|---|
| CER | 1,810 | 653 | 280 | 247 |
| DWR | 509 | 661 | 201 | 178 |
| S6a ULR | 2,563 | 780 | 307 | 286 |
| S6a ULA, 3 APNs | 11,540 | 1,124 | 718 | 684 |
| S6a ULA, 30 APNs | 94,475 | 3,790 | 3,219 | 3,037 |
| Gx CCR | 3,082 | 808 | 407 | 379 |
| 64 KB of unknown AVPs | 119,186,023 | 18,522 | 18,559 | 17,639 |

The pattern is the same as on the Mac: single calls lose on the smallest messages (DWR) and win everywhere else, and batching wins everywhere. Checks that pass on Linux too: the checksums of all four corpora I ran there, the encode round trip, and the crash message.

## Limits

- Tested on macOS (Apple silicon) and Linux arm64 (a VM). Linux x86-64 is not tested.
- Medians of 3 short runs, one machine. The full benchmark uses 5 runs of 2 s.
- The wrapper has no conversion to the npm package's object shape, so replacing that package in an application needs an adapter.
- A view is valid until the next decode call, because the library reuses one result table. `decodeBatch` also reuses one framing buffer, so `msg.bytes(i)` from an earlier call can change after the next one; copy what you keep (`Buffer.from(...)`, or read the string). A table that grows leaves older views on the old table, which stays readable but is not refreshed.
- Calls the library refuses (a trap) are reported as errors; the wrapper checks `blood_last_trap_code()` when a call returns 0. The names cache holds at most 10,000 entries. Builder numbers outside 0 to 4294967295 throw a `RangeError`.
