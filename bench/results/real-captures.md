# Real-capture results

`bench/real/check_captures.py` reads Diameter messages out of public captures with tshark 4.6.0
and compares them with the decoder. Captures (not stored here, see `fetch.sh`):

- Wireshark `test/captures` (commit f1c4ff80b4b5): `diameter_coverage.pcapng` (a coverage capture for the dissector),
  `diameter_dup_ids.pcap`, `diameter_x509_nesting.pcap`, `diameter_null_data.pcap`
- nDPI `tests/cfgs/default/pcap/diameter.pcap` (commit def6d4834862)

For each message the decoder and tshark must agree on the command code, application id,
hop-by-hop id, end-to-end id and the AVP codes in order, and decode then encode must give
back the same bytes.

Result: 107 messages, 107 agree. For 105 of them the AVP codes in order were compared as well; the other 2 share a frame with another message, so only the command, application and ids were compared.

- `diameter_coverage.pcapng`: 97 packets, 95 are messages. The other 2 are bare AVP lists that
  Wireshark dissects inside other protocols; they have no Diameter header and the decoder refuses them.
- `diameter_null_data.pcap` is not usable: tshark 4.6.0 crashes on it (segmentation fault), and it
  is a Wireshark "upper PDU" capture whose payloads are dissector tags, not messages.
- The set includes unknown command 9999, vendor AVPs missing from the dictionary and Mandatory-bit
  AVPs the dictionary does not know. A first run refused the unknown-mandatory message: that check
  was removed, and such an AVP is now reported by `Message.unsupported_mandatory`.
- The check was repeated after the decoder began to require Grouped AVP lengths to be a multiple of 4 and
  Time and Application-Id AVPs to be four bytes: the same 107 messages agree.
