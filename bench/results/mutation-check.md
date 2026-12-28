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
| encode drops the vendor id | caught | 5 |

16 of 16 mutations caught.
