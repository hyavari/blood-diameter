// go-diameter (fiorix v4.6.0) decode benchmark over the same corpus.
//
//	go run . verify <corpus.bin>
//	go run . bench  <corpus.bin> [secs=2] [runs=5]
package main

import (
	"bytes"
	"encoding/binary"
	"fmt"
	"os"
	"sort"
	"strconv"
	"time"

	"github.com/fiorix/go-diameter/v4/diam"
	"github.com/fiorix/go-diameter/v4/diam/datatype"
	"github.com/fiorix/go-diameter/v4/diam/dict"
)

func readCorpus(path string) [][]byte {
	b, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	var msgs [][]byte
	for off := 0; off+4 <= len(b); {
		n := int(binary.BigEndian.Uint32(b[off:]))
		msgs = append(msgs, b[off+4:off+4+n])
		off += 4 + n
	}
	return msgs
}

// fingerprint matches the Node and Blood implementations: FNV-1a (32 bit) over a canonical byte
// stream (see node/lib.js). Four AVPs are typed differently by go-diameter's dictionary than by the
// public diameter-dictionary the other two use; the exceptions are marked below.
type fp struct{ h uint32 }

func (f *fp) b(x byte)     { f.h = (f.h ^ uint32(x)) * 16777619 }
func (f *fp) u32(v uint32) { f.b(byte(v >> 24)); f.b(byte(v >> 16)); f.b(byte(v >> 8)); f.b(byte(v)) }
func (f *fp) bytes(s string) {
	f.u32(uint32(len(s)))
	for i := 0; i < len(s); i++ {
		f.b(s[i])
	}
}

func fingerprintAVPs(f *fp, avps []*diam.AVP, app uint32) {
	for _, a := range avps {
		v := a.Data
		_, isUnknown := v.(datatype.Unknown)
		// Exception 1: Service-Selection (493) is missing from go-diameter's dictionary (Unknown);
		// the public dictionary types it as a UTF8String.
		serviceSelection := isUnknown && a.VendorID == 0 && a.Code == 493
		if isUnknown && !serviceSelection {
			f.b(0xA2)
			continue
		}
		f.b(0xA1)
		f.u32(a.VendorID)
		f.u32(a.Code)
		switch x := v.(type) {
		case datatype.Unsigned32:
			// Exception 2: Auth-Application-Id (258), Result-Code (268), Acct-Application-Id (259),
			// Authorization-Lifetime (291), Experimental-Result-Code (298) and Inband-Security-Id (299)
			// are Unsigned32 here, AppId, Integer32 or enumerated in the public dictionary: their
			// values are not included.
			skip := a.VendorID == 0 && (a.Code == 258 || a.Code == 259 || a.Code == 268 || a.Code == 291 || a.Code == 298 || a.Code == 299)
			if !skip {
				f.u32(uint32(x))
			}
		case datatype.UTF8String:
			f.bytes(string(x))
		case datatype.DiameterIdentity:
			f.bytes(string(x))
		case datatype.OctetString:
			// Exception 3: Framed-IP-Address (8) is an octet string here, an IPAddress in the public
			// dictionary: its bytes are not included.
			if !(a.VendorID == 0 && a.Code == 8) {
				f.bytes(string(x))
			}
		case datatype.DiameterURI:
			// Exception 4: Redirect-Host (292) is a DiameterURI here, a UTF8String in the public dictionary.
			f.bytes(string(x))
		case datatype.Unknown:
			f.bytes(string(x)) // Service-Selection, as a string
		case *diam.GroupedAVP:
			f.b(0xB1)
			fingerprintAVPs(f, x.AVP, app)
			f.b(0xB2)
		case datatype.Grouped:
			f.b(0xB1)
			if g, _ := diam.DecodeGrouped(x, app, dict.Default); g != nil {
				fingerprintAVPs(f, g.AVP, app)
			}
			f.b(0xB2)
		}
	}
}

func fingerprint(msg *diam.Message) uint32 {
	f := &fp{h: 2166136261}
	f.u32(msg.Header.CommandCode)
	f.u32(msg.Header.ApplicationID)
	f.u32(msg.Header.HopByHopID)
	f.u32(msg.Header.EndToEndID)
	fingerprintAVPs(f, msg.AVP, msg.Header.ApplicationID)
	return f.h
}

func main() {
	mode, file := os.Args[1], os.Args[2]
	msgs := readCorpus(file)
	if mode == "encode" {
		secs, runs := 2.0, 5
		if len(os.Args) > 3 {
			secs, _ = strconv.ParseFloat(os.Args[3], 64)
		}
		if len(os.Args) > 4 {
			runs, _ = strconv.Atoi(os.Args[4])
		}
		encodeBench(file, msgs, secs, runs)
		return
	}
	if mode == "robust" {
		robust(msgs)
		return
	}
	if mode == "verify" {
		for _, m := range msgs {
			msg, err := diam.ReadMessage(bytes.NewReader(m), dict.Default)
			if err != nil || msg == nil {
				fmt.Println("ERROR", err)
				continue
			}
			fmt.Printf("%d %d\n", msg.Header.CommandCode, fingerprint(msg))
		}
		return
	}
	secs, runs := 2.0, 5
	if len(os.Args) > 3 {
		secs, _ = strconv.ParseFloat(os.Args[3], 64)
	}
	if len(os.Args) > 4 {
		runs, _ = strconv.Atoi(os.Args[4])
	}
	total := 0
	for _, m := range msgs {
		total += len(m)
	}
	// go-diameter decodes Grouped AVPs inside ReadMessage, so the timed work is the whole decode.
	pass := func() uint64 {
		var sink uint64
		r := bytes.NewReader(nil)
		for _, m := range msgs {
			r.Reset(m)
			msg, err := diam.ReadMessage(r, dict.Default)
			if err == nil && msg != nil {
				sink += uint64(len(msg.AVP))
			}
		}
		return sink
	}
	pass()
	pass()
	var rates []float64
	var sink uint64
	for r := 0; r < runs; r++ {
		n := 0
		t0 := time.Now()
		for time.Since(t0).Seconds() < secs {
			sink += pass()
			n += len(msgs)
		}
		rates = append(rates, float64(n)/time.Since(t0).Seconds())
	}
	sort.Float64s(rates)
	med := rates[len(rates)/2]
	fmt.Printf("{\"impl\":\"go-diameter-4.6.0\",\"file\":\"%s\",\"messages\":%d,\"avgBytes\":%d,\"medianMsgPerSec\":%d,\"medianNsPerMsg\":%d,\"medianMBps\":%.1f,\"minMsgPerSec\":%d,\"maxMsgPerSec\":%d,\"runs\":%d,\"sink\":%d}\n",
		file, len(msgs), total/len(msgs), int64(med), int64(1e9/med), med*float64(total)/float64(len(msgs))/1e6, int64(rates[0]), int64(rates[len(rates)-1]), runs, sink%10)
}

// encodeBench decodes every message once, then serializes them repeatedly (go-diameter's
// Serialize writes the stored AVPs back out).
func encodeBench(file string, raw [][]byte, secs float64, runs int) {
	var decoded []*diam.Message
	identical, total := 0, 0
	for _, m := range raw {
		msg, err := diam.ReadMessage(bytes.NewReader(m), dict.Default)
		if err != nil || msg == nil {
			continue
		}
		var buf bytes.Buffer
		msg.WriteTo(&buf)
		if bytes.Equal(buf.Bytes(), m) {
			identical++
		}
		decoded = append(decoded, msg)
		total += len(m)
	}
	var buf bytes.Buffer
	pass := func() int {
		n := 0
		for _, d := range decoded {
			buf.Reset()
			d.WriteTo(&buf)
			n += buf.Len()
		}
		return n
	}
	pass()
	pass()
	var rates []float64
	sink := 0
	for r := 0; r < runs; r++ {
		n := 0
		t0 := time.Now()
		for time.Since(t0).Seconds() < secs {
			sink += pass()
			n += len(decoded)
		}
		rates = append(rates, float64(n)/time.Since(t0).Seconds())
	}
	sort.Float64s(rates)
	med := rates[len(rates)/2]
	fmt.Printf("{\"impl\":\"go-diameter-4.6.0\",\"op\":\"encode\",\"file\":\"%s\",\"messages\":%d,\"identical\":%d,\"avgBytes\":%d,\"medianMsgPerSec\":%d,\"medianNsPerMsg\":%d,\"minMsgPerSec\":%d,\"maxMsgPerSec\":%d,\"runs\":%d,\"sink\":%d}\n",
		file, len(raw), identical, total/len(decoded), int64(med), int64(1e9/med), int64(rates[0]), int64(rates[len(rates)-1]), runs, sink%10)
}

// robust decodes every (malformed) message, counting accepted, refused, panicked and hung
// (over 10 s) messages. The slowest time is the time inside ReadMessage only.
func robust(msgs [][]byte) {
	ok, refused, panicked, hung := 0, 0, 0, 0
	var worst time.Duration
	for _, m := range msgs {
		type res struct {
			ok, panicked bool
			took         time.Duration
		}
		ch := make(chan res, 1)
		go func() {
			defer func() {
				if r := recover(); r != nil {
					ch <- res{panicked: true}
				}
			}()
			t0 := time.Now()
			msg, err := diam.ReadMessage(bytes.NewReader(m), dict.Default)
			ch <- res{ok: err == nil && msg != nil, took: time.Since(t0)}
		}()
		select {
		case r := <-ch:
			switch {
			case r.panicked:
				panicked++
			case r.ok:
				ok++
			default:
				refused++
			}
			if r.took > worst {
				worst = r.took
			}
		case <-time.After(10 * time.Second):
			hung++
		}
	}
	fmt.Printf("{\"impl\":\"go-diameter-4.6.0\",\"messages\":%d,\"accepted\":%d,\"refused\":%d,\"crashed\":%d,\"hung\":%d,\"worstMsUs\":%d}\n",
		len(msgs), ok, refused, panicked, hung, worst.Microseconds())
}
