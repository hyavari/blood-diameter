# Mutation check

Each row breaks one check in a scratch copy and runs `blood test` there.

| Mutation | Result | Tests failed |
|---|---|---|
| AVP shorter than its header is accepted | caught | 2 |
| AVP may run past its parent | caught | 6 |
| no limit on group nesting | caught | 2 |
| Unsigned32 size not checked | caught | 1 |
| Application-Id and Time sizes not checked | caught | 2 |
| group length not required to be a multiple of 4 | caught | 1 |
| message longer than the buffer accepted | caught | 6 |
| message longer than the buffer reported as BadLength | caught | 1 |
| version not checked | caught | 1 |
| empty dictionary slot matched before the empty marker | caught | 2 |
| Builder.finish ignores a length overflow | caught | 2 |
| Builder.finish ignores a command code above 24 bits | caught | 1 |
| Builder pads to 8 bytes instead of 4 | caught | 14 |
| encode leaves a partial message when it fails | caught | 1 |
| Time and Application-Id sizes also checked for vendor AVPs | caught | 1 |
| diam_encode reads data outside its buffer | caught | 1 |
| diam_encode accepts an end that does not nest | caught | 1 |
| diam_encode accepts a table shorter than its AVP count | caught | 2 |
| diam_encode has no limit on group nesting | caught | 1 |
| diam_encode encodes the block of a failed decode | caught | 1 |
| diam_encode accepts a vendor without the Vendor flag | caught | 1 |
| diam_encode does not count the output size first | caught | 1 |
| diam_decode_batch ignores bytes after the last message | caught | 1 |
| diam_avp_key does not check its output size | caught | 1 |
| encode ignores the command code size | caught | 1 |
| encode drops the vendor id | caught | 5 |

26 of 26 mutations caught.
