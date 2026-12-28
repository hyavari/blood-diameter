'use strict';
// Prints "<command> <fingerprint>" for every message of a corpus file.
const { readCorpus, codec, fingerprint } = require('./lib');
const out = [];
for (const m of readCorpus(process.argv[2])) {
  const msg = codec.decodeMessage(m);
  out.push(`${msg.header.commandCode} ${fingerprint(msg)}`);
}
console.log(out.join('\n'));
