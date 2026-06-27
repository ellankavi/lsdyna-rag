// Phase 0 spike (Go) — EMBEDDER equivalence using fastembed-go.
//
// Runs all-MiniLM-L6-v2 on each text in data/fixtures/embed_golden.json and
// compares to the Python/Chroma expected vector (cosine similarity + max abs
// diff). This is the finicky one: fastembed-go wraps onnxruntime, so the
// onnxruntime shared library must be installed and locatable (see README.md).
//
// If init fails with a library-not-found error, that's the ORT setup issue,
// not a logic bug — fix per README and re-run. The pure-stdlib retrieval check
// lives in go/retrieval_spike and does not need any of this.
//
// Run:  go mod tidy && go run . [dataDir]      (dataDir defaults to ../../data)
package main

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"

	fastembed "github.com/anush008/fastembed-go"
)

const cosPass = 0.99

type goldenItem struct {
	Keyword        string    `json:"keyword"`
	Filename       string    `json:"filename"`
	Text           string    `json:"text"`
	ExpectedVector []float32 `json:"expected_vector"`
}

func cosine(a, b []float32) float64 {
	var dot, na, nb float64
	for i := range a {
		dot += float64(a[i]) * float64(b[i])
		na += float64(a[i]) * float64(a[i])
		nb += float64(b[i]) * float64(b[i])
	}
	d := math.Sqrt(na) * math.Sqrt(nb)
	if d < 1e-12 {
		d = 1e-12
	}
	return dot / d
}

func maxAbsDiff(a, b []float32) float64 {
	var m float64
	for i := range a {
		d := math.Abs(float64(a[i] - b[i]))
		if d > m {
			m = d
		}
	}
	return m
}

func main() {
	dataDir := "../../data"
	if len(os.Args) > 1 {
		dataDir = os.Args[1]
	}

	raw, err := os.ReadFile(filepath.Join(dataDir, "fixtures", "embed_golden.json"))
	if err != nil {
		panic(err)
	}
	var items []goldenItem
	if err := json.Unmarshal(raw, &items); err != nil {
		panic(err)
	}

	model, err := fastembed.NewFlagEmbedding(&fastembed.InitOptions{
		Model:     fastembed.AllMiniLML6V2,
		CacheDir:  "model_cache",
		MaxLength: 256,
	})
	if err != nil {
		fmt.Println("fastembed init FAILED (likely onnxruntime lib not found):")
		fmt.Println("  ", err)
		fmt.Println("see go/embed_spike/README.md for ORT setup, then re-run.")
		os.Exit(1)
	}
	defer model.Destroy()

	docs := make([]string, len(items))
	for i, it := range items {
		docs[i] = it.Text
	}
	embeddings, err := model.Embed(docs, 25)
	if err != nil {
		panic(err)
	}

	pass := 0
	fmt.Println("=== EMBEDDER CHECK (fastembed-go all-MiniLM-L6-v2) ===")
	for i, it := range items {
		cos := cosine(embeddings[i], it.ExpectedVector)
		mad := maxAbsDiff(embeddings[i], it.ExpectedVector)
		ok := cos >= cosPass
		if ok {
			pass++
		}
		status := "CHECK"
		if ok {
			status = "PASS"
		}
		fmt.Printf("  %-32s cos=%.5f maxdiff=%.5f %s\n", it.Keyword, cos, mad, status)
	}
	fmt.Printf("embedder: %d/%d items cos>=%.2f\n", pass, len(items), cosPass)
	if pass == len(items) {
		fmt.Println("PHASE 0 (Go embedder): GREEN ✅")
	} else {
		fmt.Println("PHASE 0 (Go embedder): review numbers (cos ~0.99+ is fine for retrieval)")
	}
}
