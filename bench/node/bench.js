'use strict';
// Usage: node bench.js <corpus.bin> [seconds-per-run=2] [runs=5]
const { readCorpus, codec } = require('./lib');
const file = process.argv[2];
const secs = Number(process.argv[3] || 2);
const runs = Number(process.argv[4] || 5);
const msgs = readCorpus(file);
const bytes = msgs.reduce((a, m) => a + m.length, 0);

function once() {
  let sink = 0;
  for (let i = 0; i < msgs.length; i++) sink += codec.decodeMessage(msgs[i]).body.length;
  return sink;
}
// warm-up: two full passes
once(); once();
const res = [];
for (let r = 0; r < runs; r++) {
  let n = 0, sink = 0;
  const t0 = process.hrtime.bigint();
  const limit = t0 + BigInt(Math.floor(secs * 1e9));
  let t1;
  do {
    sink += once();
    n += msgs.length;
    t1 = process.hrtime.bigint();
  } while (t1 < limit);
  const sec = Number(t1 - t0) / 1e9;
  res.push({ msgPerSec: n / sec, nsPerMsg: (sec * 1e9) / n, mbPerSec: (n * (bytes / msgs.length)) / sec / 1e6, sink });
}
res.sort((a, b) => a.msgPerSec - b.msgPerSec);
const med = res[Math.floor(res.length / 2)];
console.log(JSON.stringify({
  impl: 'node-diameter-0.10.2', file: file.split('/').pop(), messages: msgs.length, avgBytes: Math.round(bytes / msgs.length),
  medianMsgPerSec: Math.round(med.msgPerSec), medianNsPerMsg: Math.round(med.nsPerMsg), medianMBps: +med.mbPerSec.toFixed(1),
  minMsgPerSec: Math.round(res[0].msgPerSec), maxMsgPerSec: Math.round(res[res.length - 1].msgPerSec), runs,
}));
