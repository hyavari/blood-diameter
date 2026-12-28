'use strict';
// Usage: LIBDIAMETER=<path> node bench.js <corpus.bin> [secs=2] [runs=5]
// Times, per message: the diameter npm package, and the C library through koffi called one message at a time,
// 100 messages per call, and the whole corpus per call. "fields" also reads Origin-Host, Origin-Realm and
// (when present) Session-Id, as an application would.
const fs = require('fs');
const path = require('path');
const { Diameter } = require('./index');
const npmCodec = require(path.join(__dirname, '..', 'bench', 'node', 'node_modules', 'diameter', 'lib', 'diameter-codec'));

const file = process.argv[2];
const secs = Number(process.argv[3] || 2);
const runs = Number(process.argv[4] || 5);
const framed = fs.readFileSync(file);
const msgs = [];
for (let off = 0; off < framed.length;) { const n = framed.readUInt32BE(off); msgs.push(framed.subarray(off + 4, off + 4 + n)); off += 4 + n; }
const d = new Diameter(process.env.LIBDIAMETER);
const N = msgs.length;
let sink = 0;

const npmFields = (body) => {
  let s = 0;
  for (let i = 0; i < body.length; i++) {
    const n = body[i][0];
    if (n === 'Origin-Host' || n === 'Origin-Realm' || n === 'Session-Id') s += body[i][1].length;
  }
  return s;
};
const viewFields = (m) => {
  let s = 0, i;
  if ((i = m.find(264)) >= 0) s += m.str(i).length;
  if ((i = m.find(296)) >= 0) s += m.str(i).length;
  if ((i = m.find(263)) >= 0) s += m.str(i).length;
  return s;
};

const cases = {
  'npm decode': () => { let s = 0; for (let i = 0; i < N; i++) s += npmCodec.decodeMessage(msgs[i]).body.length; return s; },
  'npm decode + fields': () => { let s = 0; for (let i = 0; i < N; i++) s += npmFields(npmCodec.decodeMessage(msgs[i]).body); return s; },
  'koffi single': () => { let s = 0; for (let i = 0; i < N; i++) s += d.decode(msgs[i]).count; return s; },
  'koffi single + fields': () => { let s = 0; for (let i = 0; i < N; i++) s += viewFields(d.decode(msgs[i])); return s; },
  'koffi batch of 100': () => { let s = 0; for (let i = 0; i < N; i += 100) { for (const m of d.decodeBatch(msgs.slice(i, i + 100))) s += m.count; } return s; },
  'koffi batch of 100 + fields': () => { let s = 0; for (let i = 0; i < N; i += 100) { for (const m of d.decodeBatch(msgs.slice(i, i + 100))) s += viewFields(m); } return s; },
  'koffi whole corpus per call': () => { let s = 0; for (const m of d.decodeFramed(framed)) s += m.count; return s; },
  'koffi whole corpus per call + fields': () => { let s = 0; for (const m of d.decodeFramed(framed)) s += viewFields(m); return s; },
};

// An empty call, for the cost of crossing into the library.
const noopNs = (() => {
  for (let i = 0; i < 2e5; i++) d.noop(i);
  const t0 = process.hrtime.bigint(); const n = 1e6;
  for (let i = 0; i < n; i++) sink += Number(d.noop(i));
  return Number(process.hrtime.bigint() - t0) / n;
})();

const out = { file: path.basename(file), messages: N, avgBytes: Math.round(framed.length / N) - 4, emptyKoffiCallNs: Math.round(noopNs), nsPerMessage: {} };
for (const [name, fn] of Object.entries(cases)) {
  sink += fn(); sink += fn();
  const rates = [];
  for (let r = 0; r < runs; r++) {
    let n = 0;
    const t0 = process.hrtime.bigint();
    const limit = t0 + BigInt(Math.floor(secs * 1e9));
    let t1;
    do { sink += fn(); n += N; t1 = process.hrtime.bigint(); } while (t1 < limit);
    rates.push(Number(t1 - t0) / n);
  }
  rates.sort((a, b) => a - b);
  out.nsPerMessage[name] = Math.round(rates[Math.floor(rates.length / 2)]);
}
out.sink = sink % 10;
console.log(JSON.stringify(out));
