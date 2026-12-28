# Security policy

blood-diameter is pre-alpha software for the pre-alpha Blood language. It decodes bytes that may come from an
untrusted peer, so a hang, a crash or a wrong result on crafted input is worth reporting.

## Reporting a problem

Please report it privately through GitHub: open the repository's **Security** tab and choose **Report a
vulnerability** (<https://github.com/hyavari/blood-diameter/security/advisories/new>). Include the bytes of
a message that triggers it if you can. Please do not open a public issue for a problem that could crash or
stall a Diameter node.

I will answer within a few days and fix confirmed problems in the next release.

## Scope

- In scope: `diameter/` (decoder, encoder, builder and name lookup).
- Out of scope: the benchmark and check programs in `bench/` and `diameter-bench/`, and problems in Blood,
  Node, Go or the libraries this project is compared with.

## Supported versions

Only the latest tagged release and the default branch. Blood has no backward compatibility before 1.0.
