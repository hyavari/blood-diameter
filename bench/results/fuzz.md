# Fuzz run

`blood test -k <name> --fuzz 30s` on the four property tests, Blood 0.0.25, Apple M2.
Each test draws random changes to a sample message (or random bytes) and must pass for every case.

| Test | Cases | Result |
|---|---|---|
| random bytes are handled | 39,229 | pass |
| random messages built from the sample are handled | 63,882 | pass |
| any message that decodes encodes to a message that decodes the same | 51,278 | pass |
| building then decoding then encoding is stable | 32,099 | pass |

186,488 cases in all, no failure.
