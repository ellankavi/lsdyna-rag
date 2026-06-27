// vectors.bin (DYRV) read/write + brute-force cosine top-k. Mirrors store.rs.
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

const magic = "DYRV"
const version uint32 = 1

type Record struct {
	Keyword  string `json:"keyword"`
	Category string `json:"category"`
	Filename string `json:"filename"`
	Pages    string `json:"pages"`
}

type Meta struct {
	Dim      int      `json:"dim"`
	Count    int      `json:"count"`
	Distance string   `json:"distance"`
	Records  []Record `json:"records"`
}

type Store struct {
	dim     int
	rows    [][]float32
	records []Record
}

func l2normalize(v []float32) {
	var n float64
	for _, x := range v {
		n += float64(x) * float64(x)
	}
	n = math.Sqrt(n)
	if n == 0 {
		n = 1
	}
	for i := range v {
		v[i] = float32(float64(v[i]) / n)
	}
}

func writeStore(dir string, dim int, vectors [][]float32, records []Record) error {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	for _, v := range vectors {
		l2normalize(v)
	}
	f, err := os.Create(filepath.Join(dir, "vectors.bin"))
	if err != nil {
		return err
	}
	defer f.Close()

	if _, err := f.Write([]byte(magic)); err != nil {
		return err
	}
	hdr := make([]byte, 12)
	binary.LittleEndian.PutUint32(hdr[0:4], version)
	binary.LittleEndian.PutUint32(hdr[4:8], uint32(len(vectors)))
	binary.LittleEndian.PutUint32(hdr[8:12], uint32(dim))
	if _, err := f.Write(hdr); err != nil {
		return err
	}
	buf := make([]byte, 4)
	for _, v := range vectors {
		for _, x := range v {
			binary.LittleEndian.PutUint32(buf, math.Float32bits(x))
			if _, err := f.Write(buf); err != nil {
				return err
			}
		}
	}

	meta := Meta{
		Dim:      dim,
		Count:    len(vectors),
		Distance: "cosine (dot product on L2-normalized vectors)",
		Records:  records,
	}
	mf, err := os.Create(filepath.Join(dir, "vectors.meta.json"))
	if err != nil {
		return err
	}
	defer mf.Close()
	enc := json.NewEncoder(mf)
	enc.SetIndent("", " ")
	return enc.Encode(&meta)
}

func loadStore(dir string) (*Store, error) {
	b, err := os.ReadFile(filepath.Join(dir, "vectors.bin"))
	if err != nil {
		return nil, err
	}
	if string(b[0:4]) != magic {
		return nil, fmt.Errorf("bad magic in vectors.bin")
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
	mb, err := os.ReadFile(filepath.Join(dir, "vectors.meta.json"))
	if err != nil {
		return nil, err
	}
	var meta Meta
	if err := json.Unmarshal(mb, &meta); err != nil {
		return nil, err
	}
	if len(meta.Records) != count {
		return nil, fmt.Errorf("meta/record count mismatch")
	}
	return &Store{dim: dim, rows: rows, records: meta.Records}, nil
}

type Hit struct {
	Record Record
	Score  float32
}

func dot(a, b []float32) float32 {
	var s float32
	for i := range a {
		s += a[i] * b[i]
	}
	return s
}

// topk: cosine (dot on unit vectors). Query is normalized here.
func (s *Store) topk(query []float32, k int, category string) []Hit {
	q := make([]float32, len(query))
	copy(q, query)
	l2normalize(q)

	type sc struct {
		score float32
		idx   int
	}
	scored := make([]sc, 0, len(s.rows))
	for i, row := range s.rows {
		if category != "" && s.records[i].Category != category {
			continue
		}
		scored = append(scored, sc{dot(q, row), i})
	}
	sort.Slice(scored, func(i, j int) bool {
		if scored[i].score != scored[j].score {
			return scored[i].score > scored[j].score
		}
		return scored[i].idx < scored[j].idx
	})
	if k > len(scored) {
		k = len(scored)
	}
	hits := make([]Hit, 0, k)
	for i := 0; i < k; i++ {
		hits = append(hits, Hit{Record: s.records[scored[i].idx], Score: scored[i].score})
	}
	return hits
}
