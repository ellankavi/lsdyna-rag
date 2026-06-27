// Phase 0 spike (Go) — RETRIEVAL only, standard library only, no deps.
//
// Parses data/vectors.bin (DYRV format) and runs dot-product top-k for each
// case in data/fixtures/retrieval_golden.json, comparing keyword order to the
// Python reference. Proves the binary parser + search are byte-correct in Go.
// The embedder check lives separately in go/embed_spike (needs onnxruntime).
//
// Run:  go run . [dataDir]      (dataDir defaults to ../../data)
package main

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
)

type record struct {
	Keyword  string `json:"keyword"`
	Category string `json:"category"`
	Filename string `json:"filename"`
	Pages    string `json:"pages"`
}
type meta struct {
	Dim     int      `json:"dim"`
	Count   int      `json:"count"`
	Records []record `json:"records"`
}
type retrCase struct {
	QueryKeyword string    `json:"query_keyword"`
	QueryVector  []float32 `json:"query_vector"`
	ExpectedTopk []string  `json:"expected_topk"`
}

func loadVectorsBin(path string) (int, [][]float32) {
	b, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	if string(b[0:4]) != "DYRV" {
		panic("bad magic in vectors.bin")
	}
	count := int(binary.LittleEndian.Uint32(b[8:12]))
	dim := int(binary.LittleEndian.Uint32(b[12:16]))
	rows := make([][]float32, count)
	off := 16
	for i := 0; i < count; i++ {
		row := make([]float32, dim)
		for j := 0; j < dim; j++ {
			row[j] = math.Float32frombits(binary.LittleEndian.Uint32(b[off : off+4]))
			off += 4
		}
		rows[i] = row
	}
	return dim, rows
}

func loadJSON(path string, v interface{}) {
	b, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	if err := json.Unmarshal(b, v); err != nil {
		panic(err)
	}
}

func dot(a, b []float32) float32 {
	var s float32
	for i := range a {
		s += a[i] * b[i]
	}
	return s
}

func main() {
	dataDir := "../../data"
	if len(os.Args) > 1 {
		dataDir = os.Args[1]
	}
	fmt.Println("data dir:", dataDir)

	dim, rows := loadVectorsBin(filepath.Join(dataDir, "vectors.bin"))
	var m meta
	loadJSON(filepath.Join(dataDir, "vectors.meta.json"), &m)
	fmt.Printf("loaded %d vectors, dim=%d\n", len(rows), dim)

	var cases []retrCase
	loadJSON(filepath.Join(dataDir, "fixtures", "retrieval_golden.json"), &cases)

	pass := 0
	for _, c := range cases {
		type sc struct {
			score float32
			idx   int
		}
		scored := make([]sc, len(rows))
		for i, r := range rows {
			scored[i] = sc{dot(c.QueryVector, r), i}
		}
		sort.Slice(scored, func(i, j int) bool {
			if scored[i].score != scored[j].score {
				return scored[i].score > scored[j].score
			}
			return scored[i].idx < scored[j].idx
		})
		got := make([]string, 0, 5)
		for i := 0; i < 5; i++ {
			got = append(got, m.Records[scored[i].idx].Keyword)
		}
		ok := true
		for i := range got {
			if got[i] != c.ExpectedTopk[i] {
				ok = false
			}
		}
		if ok {
			pass++
		} else {
			fmt.Printf("  MISMATCH %s: got %v expected %v\n", c.QueryKeyword, got, c.ExpectedTopk)
		}
	}
	fmt.Printf("retrieval: %d/%d cases match Python reference\n", pass, len(cases))
	if pass == len(cases) {
		fmt.Println("PHASE 0 (Go retrieval): GREEN ✅  — embedder check is in go/embed_spike")
	}
}
