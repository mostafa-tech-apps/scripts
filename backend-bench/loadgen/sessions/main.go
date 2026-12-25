// sessions simulates N concurrent users. Each holds one keep-alive connection
// and requests a random item, then thinks for -think before the next request.
// Only requests started inside the hold window (after ramp-up) are measured.
package main

import (
	"bufio"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math/rand/v2"
	"net"
	"net/http"
	"os"
	"slices"
	"sync"
	"sync/atomic"
	"time"
)

var (
	addr  = flag.String("addr", "server:8080", "host:port")
	n     = flag.Int("n", 1000, "concurrent sessions")
	think = flag.Duration("think", 5*time.Second, "pause between requests")
	ramp  = flag.Duration("ramp", 20*time.Second, "time over which sessions connect")
	hold  = flag.Duration("hold", 30*time.Second, "measurement window")

	mu                       sync.Mutex
	latencies                []float64
	ok, connErr, reqErr, bad atomic.Int64
	open                     atomic.Int64
)

func session(from, to time.Time) {
	time.Sleep(rand.N(*ramp))
	var c net.Conn
	var r *bufio.Reader
	var local []float64
	for time.Now().Before(to) {
		measured := func(t time.Time) bool { return t.After(from) && t.Before(to) }
		if c == nil {
			start := time.Now()
			conn, err := net.DialTimeout("tcp", *addr, 5*time.Second)
			if err != nil {
				if measured(start) || start.Before(from) {
					connErr.Add(1)
				}
				time.Sleep(time.Second)
				continue
			}
			c, r = conn, bufio.NewReaderSize(conn, 512)
			open.Add(1)
		}
		start := time.Now()
		c.SetDeadline(start.Add(10 * time.Second))
		_, err := fmt.Fprintf(c, "GET /items/%d HTTP/1.1\r\nHost: bench\r\n\r\n", rand.IntN(10000)+1)
		var res *http.Response
		if err == nil {
			res, err = http.ReadResponse(r, nil)
		}
		if err == nil {
			_, err = io.Copy(io.Discard, res.Body)
			res.Body.Close()
		}
		if err != nil {
			if measured(start) {
				reqErr.Add(1)
			}
			c.Close()
			c = nil
			open.Add(-1)
			continue
		}
		if measured(start) {
			if res.StatusCode != 200 {
				bad.Add(1)
			} else {
				ok.Add(1)
				local = append(local, float64(time.Since(start).Microseconds())/1000)
			}
		}
		if res.Close {
			c.Close()
			c = nil
			open.Add(-1)
		}
		time.Sleep(*think)
	}
	mu.Lock()
	latencies = append(latencies, local...)
	mu.Unlock()
}

func main() {
	flag.Parse()
	from := time.Now().Add(*ramp + *think)
	to := from.Add(*hold)
	var wg sync.WaitGroup
	for range *n {
		wg.Add(1)
		go func() { defer wg.Done(); session(from, to) }()
	}
	time.Sleep(time.Until(to.Add(-time.Second)))
	openAtEnd := open.Load()
	wg.Wait()
	slices.Sort(latencies)
	pct := func(p float64) float64 {
		if len(latencies) == 0 {
			return 0
		}
		return latencies[int(p*float64(len(latencies)-1))]
	}
	json.NewEncoder(os.Stdout).Encode(map[string]any{
		"sessions": *n, "open": openAtEnd, "ok": ok.Load(),
		"connect_errors": connErr.Load(), "request_errors": reqErr.Load(), "bad_status": bad.Load(),
		"rps": float64(ok.Load()) / hold.Seconds(),
		"p50_ms": pct(0.50), "p99_ms": pct(0.99),
	})
}
