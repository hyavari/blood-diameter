'use strict';
// Usage: node encode.js <corpus.bin> [secs=2] [runs=5]. Messages are decoded once, then encoded repeatedly.
const { readCorpus, codec } = require('./lib');
const file = process.argv[2], secs = Number(process.argv[3] || 2), runs = Number(process.argv[4] || 5);
const raw = readCorpus(file);
const msgs = [];
let identical = 0, failed = 0;
for (const m of raw) {
  const d = codec.decodeMessage(m);
  try { if (codec.encodeMessage(d).equals(m)) identical++; msgs.push(d); } catch (e) { failed++; }
}
if (failed > 0 || msgs.length === 0) {
  console.log(JSON.stringify({ impl: 'node-diameter-0.10.2', op: 'encode', file: file.split('/').pop(), messages: raw.length, identical, cannotEncode: failed }));
  process.exit(0);
}
const bytes = raw.reduce((a, m) => a + m.length, 0);
const once = () => { let s = 0; for (const d of msgs) s += codec.encodeMessage(d).length; return s; };
once(); once();
const rates = [];
for (let r = 0; r < runs; r++) {
  let n = 0, sink = 0;
  const t0 = process.hrtime.bigint(), limit = t0 + BigInt(Math.floor(secs * 1e9));
  let t1;
  do { sink += once(); n += msgs.length; t1 = process.hrtime.bigint(); } while (t1 < limit);
  rates.push(n / (Number(t1 - t0) / 1e9));
}
rates.sort((a, b) => a - b);
const med = rates[Math.floor(rates.length / 2)];
console.log(JSON.stringify({ impl: 'node-diameter-0.10.2', op: 'encode', file: file.split('/').pop(), messages: raw.length, identical,
  avgBytes: Math.round(bytes / raw.length), medianMsgPerSec: Math.round(med), medianNsPerMsg: Math.round(1e9 / med),
  minMsgPerSec: Math.round(rates[0]), maxMsgPerSec: Math.round(rates[rates.length - 1]), runs }));
