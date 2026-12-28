'use strict';
// The messages that stop the diameter npm package must not stop this one.
const fs = require('fs');
const path = require('path');
const { Diameter } = require('./index');
const d = new Diameter(process.env.LIBDIAMETER);
const framed = fs.readFileSync(path.join(__dirname, '..', 'bench', 'corpus', 'malformed.bin'));

// Message 20 of the malformed corpus: 964 bytes, an AVP at offset 112 whose length field is 0.
const msgs = [];
for (let off = 0; off < framed.length;) { const n = framed.readUInt32BE(off); msgs.push(framed.subarray(off + 4, off + 4 + n)); off += 4 + n; }
const m = d.decode(msgs[20]);
console.log(`message 20 (${msgs[20].length} bytes): status ${m.status} (${m.error})`);

// The whole malformed corpus, one call per message and one call for all of it.
const t0 = process.hrtime.bigint();
let ok = 0, bad = 0;
for (const x of msgs) { if (d.decode(x).status === 0) ok++; else bad++; }
const t1 = process.hrtime.bigint();
const all = d.decodeFramed(framed);
let ok2 = 0;
for (const x of all) if (x.status === 0) ok2++;
const t2 = process.hrtime.bigint();
console.log(`${msgs.length} malformed messages, one call each: ${ok} accepted, ${bad} refused, ${Number(t1 - t0) / 1e6} ms`);
console.log(`one call for all: ${ok2} accepted, ${all.length - ok2} refused, ${Number(t2 - t1) / 1e6} ms`);
if (m.status === 0 || ok !== ok2) { console.log('UNEXPECTED'); process.exit(1); }
console.log('survived');
