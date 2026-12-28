'use strict';
// Decode one message of a corpus in its own process: prints "ok" or "refused" (exit 0); a crash exits non-zero.
const { readCorpus, codec } = require('./lib');
const m = readCorpus(process.argv[2])[Number(process.argv[3])];
const t0 = process.hrtime.bigint();
let r = 'ok';
try { codec.decodeMessage(m); } catch (e) { r = 'refused'; }
console.log(r, Number((process.hrtime.bigint() - t0) / 1000n));
