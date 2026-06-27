// Phase 2 golden tests: validate + format must reproduce the Python output
// (data/fixtures/, shared with the Rust port) over examples/.
// Run: `go test` from go/dyna_rag/ (cwd = package dir, so ../../ = repo root).
package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func repoPath(parts ...string) string {
	return filepath.Join(append([]string{"..", ".."}, parts...)...)
}

type goldenDeck struct {
	Deck   string  `json:"deck"`
	Issues []Issue `json:"issues"`
}

func loadGoldenDecks(t *testing.T) []goldenDeck {
	b, err := os.ReadFile(repoPath("data", "fixtures", "validate_golden.jsonl"))
	if err != nil {
		t.Fatalf("read validate_golden.jsonl: %v", err)
	}
	var out []goldenDeck
	for _, line := range strings.Split(string(b), "\n") {
		if strings.TrimSpace(line) == "" {
			continue
		}
		var g goldenDeck
		if err := json.Unmarshal([]byte(line), &g); err != nil {
			t.Fatalf("parse golden line: %v", err)
		}
		out = append(out, g)
	}
	return out
}

func TestValidateMatchesPythonGoldens(t *testing.T) {
	yamlDir := repoPath("keyword_yaml")
	mismatches := 0
	decks := loadGoldenDecks(t)
	for _, g := range decks {
		blocks, err := parseKeyfile(repoPath("examples", g.Deck))
		if err != nil {
			t.Fatalf("parse %s: %v", g.Deck, err)
		}
		got := validateBlocks(blocks, yamlDir)
		same := len(got) == len(g.Issues)
		if same {
			for i := range got {
				if got[i] != g.Issues[i] {
					same = false
					break
				}
			}
		}
		if !same {
			mismatches++
			if mismatches <= 5 {
				t.Errorf("VALIDATE MISMATCH %s: got %d issues, want %d", g.Deck, len(got), len(g.Issues))
				for i := range got {
					if i >= len(g.Issues) || got[i] != g.Issues[i] {
						t.Logf("   got : %+v", got[i])
						if i < len(g.Issues) {
							t.Logf("   want: %+v", g.Issues[i])
						}
					}
				}
			}
		}
	}
	t.Logf("validate: %d decks checked, %d mismatches", len(decks), mismatches)
	if mismatches != 0 {
		t.Fatalf("validate diverged from Python goldens (%d decks)", mismatches)
	}
}

func TestFormatMatchesPythonGoldens(t *testing.T) {
	yamlDir := repoPath("keyword_yaml")
	mismatches, n := 0, 0
	for _, g := range loadGoldenDecks(t) {
		goldenPath := repoPath("data", "fixtures", "format_golden", g.Deck)
		want, err := os.ReadFile(goldenPath)
		if err != nil {
			continue // stale/missing golden — skip
		}
		got, err := formatDeck(repoPath("examples", g.Deck), yamlDir)
		if err != nil {
			t.Fatalf("format %s: %v", g.Deck, err)
		}
		n++
		if got != string(want) {
			mismatches++
			if mismatches <= 5 {
				gl := strings.Split(got, "\n")
				wl := strings.Split(string(want), "\n")
				diffAt := -1
				for i := 0; i < len(gl) || i < len(wl); i++ {
					var a, b string
					if i < len(gl) {
						a = gl[i]
					}
					if i < len(wl) {
						b = wl[i]
					}
					if a != b {
						diffAt = i + 1
						t.Errorf("FORMAT MISMATCH %s (first diff line %d)", g.Deck, diffAt)
						t.Logf("   got : %q", a)
						t.Logf("   want: %q", b)
						break
					}
				}
			}
		}
	}
	t.Logf("format: %d decks checked, %d mismatches", n, mismatches)
	if mismatches != 0 {
		t.Fatalf("format diverged from Python goldens (%d decks)", mismatches)
	}
}

func TestFormatSecondPassMatchesPython(t *testing.T) {
	yamlDir := repoPath("keyword_yaml")
	mismatches := 0
	for _, g := range loadGoldenDecks(t) {
		once, err := os.ReadFile(repoPath("data", "fixtures", "format_golden", g.Deck))
		if err != nil {
			continue
		}
		want2, err := os.ReadFile(repoPath("data", "fixtures", "format2_golden", g.Deck))
		if err != nil {
			continue
		}
		got2 := formatDeckText(string(once), yamlDir)
		if got2 != string(want2) {
			mismatches++
			if mismatches <= 5 {
				t.Errorf("SECOND-PASS MISMATCH %s", g.Deck)
			}
		}
	}
	if mismatches != 0 {
		t.Fatalf("second-pass format diverged from Python (%d decks)", mismatches)
	}
}
