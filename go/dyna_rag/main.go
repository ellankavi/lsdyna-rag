// dyna_rag (Go port) — standalone LS-DYNA keyword RAG.
//
// Mirrors the Rust port: replaces ChromaDB + rag.py + build_vectordb.py with a
// single binary. Same all-MiniLM-L6-v2 model via fastembed-go.
//
//	dyna_rag build   [--yaml-dir D] [--out D]
//	dyna_rag search  "query" [-k N] [--category C] [--data D] [--yaml-dir D]
package main

import (
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"gopkg.in/yaml.v3"
)

// Docs per forward pass — small to keep peak memory low (mirrors Rust BATCH).
const batch = 16

// Directory holding the seeded model files (model.onnx, tokenizer.json, ...).
const modelDir = "model"

// Tokenizer truncation length (matches the original Chroma / Rust build).
const maxLength = 256

// onnxLibPath finds the onnxruntime shared library. onnxruntime_go defaults to
// "onnxruntime.so" (wrong on macOS), so we locate the real lib and set it
// before initializing the environment. Used by embed.go's NewEmbedder.
func onnxLibPath() string {
	if p := os.Getenv("ONNXRUNTIME_LIB_PATH"); p != "" {
		return p
	}
	candidates := []string{
		// macOS (Homebrew: Apple Silicon, then Intel)
		"/opt/homebrew/lib/libonnxruntime.dylib",
		"/opt/homebrew/opt/onnxruntime/lib/libonnxruntime.dylib",
		"/usr/local/lib/libonnxruntime.dylib",
		"/usr/local/opt/onnxruntime/lib/libonnxruntime.dylib",
		// Linux
		"/usr/lib/libonnxruntime.so",
		"/usr/local/lib/libonnxruntime.so",
	}
	for _, c := range candidates {
		if _, err := os.Stat(c); err == nil {
			return c
		}
	}
	return ""
}

func newEmbedder() (*Embedder, error) {
	return NewEmbedder(modelDir, maxLength)
}

func cmdBuild(args []string) error {
	fs := flag.NewFlagSet("build", flag.ExitOnError)
	yamlDir := fs.String("yaml-dir", "../../keyword_yaml", "directory of *.yaml keyword files")
	out := fs.String("out", "../../data", "output data directory")
	_ = fs.Parse(args)

	fmt.Fprintf(os.Stderr, "loading corpus from %s ...\n", *yamlDir)
	corpus, err := loadCorpus(*yamlDir)
	if err != nil {
		return err
	}
	fmt.Fprintf(os.Stderr, "  %d keyword docs\n", len(corpus))

	texts := make([]string, len(corpus))
	records := make([]Record, len(corpus))
	for i, d := range corpus {
		texts[i] = buildDocText(&d.raw)
		records[i] = Record{Keyword: d.keyword, Category: d.category, Filename: d.filename, Pages: d.pages}
	}

	fmt.Fprintln(os.Stderr, "embedding (downloads model on first run) ...")
	model, err := newEmbedder()
	if err != nil {
		return fmt.Errorf("fastembed init failed (onnxruntime lib not found?): %w", err)
	}
	defer model.Destroy()

	embeddings, err := model.Embed(texts, batch)
	if err != nil {
		return err
	}
	dim := 0
	if len(embeddings) > 0 {
		dim = len(embeddings[0])
	}
	fmt.Fprintf(os.Stderr, "  embedded %d docs, dim=%d\n", len(embeddings), dim)

	if err := writeStore(*out, dim, embeddings, records); err != nil {
		return err
	}
	fmt.Fprintf(os.Stderr, "wrote %s/vectors.bin (+ vectors.meta.json)\n", *out)
	return nil
}

func purposeLine(yamlDir, filename string) string {
	b, err := os.ReadFile(filepath.Join(yamlDir, filename))
	if err != nil {
		return ""
	}
	var d struct {
		Purpose string `yaml:"purpose"`
	}
	if err := yaml.Unmarshal(b, &d); err != nil {
		return ""
	}
	return truncateChars(strings.TrimSpace(d.Purpose), 120)
}

func cmdSearch(args []string) error {
	fs := flag.NewFlagSet("search", flag.ExitOnError)
	k := fs.Int("k", 5, "number of results")
	category := fs.String("category", "", "restrict to a category (e.g. MAT)")
	data := fs.String("data", "../../data", "data directory holding vectors.bin")
	yamlDir := fs.String("yaml-dir", "../../keyword_yaml", "yaml directory for purpose lines")

	// Go's flag package stops at the first non-flag arg, so flags placed after
	// the query (as clap/Rust allows) would be ignored. Split flags from the
	// positional query first so order doesn't matter. Our value-taking flags:
	valueFlags := map[string]bool{"-k": true, "--category": true, "--data": true, "--yaml-dir": true}
	var flagArgs, queryParts []string
	for i := 0; i < len(args); i++ {
		a := args[i]
		if strings.HasPrefix(a, "-") {
			flagArgs = append(flagArgs, a)
			if !strings.Contains(a, "=") && valueFlags[a] && i+1 < len(args) {
				flagArgs = append(flagArgs, args[i+1])
				i++
			}
		} else {
			queryParts = append(queryParts, a)
		}
	}
	_ = fs.Parse(flagArgs)

	query := strings.Join(queryParts, " ")
	if query == "" {
		return fmt.Errorf("usage: dyna_rag search \"query text\" [-k N] [--category C]")
	}

	store, err := loadStore(*data)
	if err != nil {
		return err
	}
	model, err := newEmbedder()
	if err != nil {
		return fmt.Errorf("fastembed init failed (onnxruntime lib not found?): %w", err)
	}
	defer model.Destroy()

	embs, err := model.Embed([]string{query}, batch)
	if err != nil {
		return err
	}
	hits := store.topk(embs[0], *k, *category)
	for i, h := range hits {
		fmt.Printf("%d. %s  [%s]  cos=%.4f\n", i+1, h.Record.Keyword, h.Record.Category, h.Score)
		if p := purposeLine(*yamlDir, h.Record.Filename); p != "" {
			fmt.Printf("   %s\n", p)
		}
	}
	return nil
}

// splitFlags separates flag tokens (and their values) from positional args, so
// flags work in any position (Go's flag package otherwise stops at the first
// positional). valueFlags lists flags that consume a following value.
func splitFlags(args []string, valueFlags map[string]bool) (flagArgs, positional []string) {
	for i := 0; i < len(args); i++ {
		a := args[i]
		if strings.HasPrefix(a, "-") {
			flagArgs = append(flagArgs, a)
			if !strings.Contains(a, "=") && valueFlags[a] && i+1 < len(args) {
				flagArgs = append(flagArgs, args[i+1])
				i++
			}
		} else {
			positional = append(positional, a)
		}
	}
	return
}

func cmdValidate(args []string) error {
	flagArgs, decks := splitFlags(args, map[string]bool{"--yaml-dir": true})
	fs := flag.NewFlagSet("validate", flag.ExitOnError)
	yamlDir := fs.String("yaml-dir", "../../keyword_yaml", "directory of *.yaml keyword files")
	_ = fs.Parse(flagArgs)
	if len(decks) == 0 {
		return fmt.Errorf("usage: dyna_rag validate <deck>... [--yaml-dir D]")
	}

	bar := strings.Repeat("=", 78)
	totalErr, totalWarn := 0, 0
	for _, p := range decks {
		if _, err := os.Stat(p); err != nil {
			fmt.Fprintf(os.Stderr, "  (missing: %s)\n", p)
			continue
		}
		fmt.Printf("\n%s\nDECK: %s\n%s\n", bar, p, bar)
		d, err := LoadDeck(p, *yamlDir)
		if err != nil {
			return err
		}
		issues := d.Validate()
		nChecked := 0
		for _, b := range d.Blocks {
			if !skipSet[b.Keyword] {
				nChecked++
			}
		}
		errs, warns := 0, 0
		for _, is := range issues {
			if is.Severity == "error" {
				errs++
			} else {
				warns++
			}
			fmt.Println(is.display())
		}
		fmt.Printf("\n  checked %d block(s)  ->  %d error(s), %d warning(s)\n", nChecked, errs, warns)
		totalErr += errs
		totalWarn += warns
	}
	fmt.Printf("\n%s\nTOTAL: %d error(s), %d warning(s)\n", bar, totalErr, totalWarn)
	if totalErr > 0 {
		os.Exit(1)
	}
	return nil
}

func cmdFormat(args []string) error {
	flagArgs, pos := splitFlags(args, map[string]bool{"-o": true, "--output": true, "--yaml-dir": true})
	fs := flag.NewFlagSet("format", flag.ExitOnError)
	var output string
	fs.StringVar(&output, "o", "", "write to this path instead of stdout")
	fs.StringVar(&output, "output", "", "write to this path instead of stdout")
	inPlace := fs.Bool("in-place", false, "rewrite the input file (original -> <path>.bak)")
	yamlDir := fs.String("yaml-dir", "../../keyword_yaml", "directory of *.yaml keyword files")
	_ = fs.Parse(flagArgs)
	if len(pos) == 0 {
		return fmt.Errorf("usage: dyna_rag format <deck> [-o out] [--in-place]")
	}
	deckPath := pos[0]
	if _, err := os.Stat(deckPath); err != nil {
		return fmt.Errorf("missing: %s", deckPath)
	}
	text, err := formatDeck(deckPath, *yamlDir)
	if err != nil {
		return err
	}
	switch {
	case *inPlace:
		src, err := os.ReadFile(deckPath)
		if err != nil {
			return err
		}
		if err := os.WriteFile(deckPath+".bak", src, 0o644); err != nil {
			return err
		}
		if err := os.WriteFile(deckPath, []byte(text), 0o644); err != nil {
			return err
		}
		fmt.Fprintf(os.Stderr, "rewrote %s (original -> %s.bak)\n", deckPath, deckPath)
	case output != "":
		if err := os.WriteFile(output, []byte(text), 0o644); err != nil {
			return err
		}
		fmt.Fprintf(os.Stderr, "wrote %s\n", output)
	default:
		fmt.Print(text)
	}
	return nil
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: dyna_rag <build|search|validate|format> ...")
		os.Exit(2)
	}
	var err error
	switch os.Args[1] {
	case "build":
		err = cmdBuild(os.Args[2:])
	case "search":
		err = cmdSearch(os.Args[2:])
	case "validate":
		err = cmdValidate(os.Args[2:])
	case "format":
		err = cmdFormat(os.Args[2:])
	default:
		fmt.Fprintf(os.Stderr, "unknown command %q (want build|search|validate|format)\n", os.Args[1])
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}
