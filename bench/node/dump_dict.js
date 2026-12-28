'use strict';
// Dump the public diameter-dictionary (the data the Node library decodes with) as
// one line per AVP: vendorId code type
const dd = require('diameter-dictionary');
const kinds = { Unknown: 0, Grouped: 1, UTF8String: 2, Unsigned32: 3, Integer32: 4, Unsigned64: 5, Integer64: 6, OctetString: 7, IPAddress: 8, Time: 9, AppId: 10 };
const out = [];
for (const a of dd.avps) {
  if (!(a.type in kinds)) throw new Error('type ' + a.type);
  out.push(`${a.vendorId} ${a.code} ${kinds[a.type]} ${a.name}`);
}
console.log(out.join('\n'));
