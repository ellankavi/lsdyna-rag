// LS-DYNA keyfile (deck) parser + keyword→YAML resolution.
// Faithful port of parse_keyfile.py (mirrors the Rust keyfile.rs).
package main

import (
	"os"
	"path/filepath"
	"strings"
	"unicode"
)

// LineEntry is a (1-based line number, text) pair.
type LineEntry struct {
	Line int
	Text string
}

// KeywordBlock is one *KEYWORD block plus its comments and data lines.
type KeywordBlock struct {
	Keyword    string // canonical *UPPERCASE
	RawKeyword string
	LineNumber int
	Comments   []LineEntry
	DataLines  []LineEntry
}

// skipSet: structural markers carrying no schema (SKIP_KEYWORDS + *COMMENT).
var skipSet = map[string]bool{
	"*KEYWORD": true, "*END": true, "*TITLE": true, "*COMMENT": true,
}

func parseKeyfileText(text string) []KeywordBlock {
	normalized := strings.ReplaceAll(text, "\r\n", "\n")
	lines := strings.Split(normalized, "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}

	var blocks []KeywordBlock
	for idx, raw := range lines {
		i := idx + 1
		line := strings.TrimRight(raw, "\r")
		stripped := strings.TrimLeftFunc(line, unicode.IsSpace)

		switch {
		case strings.HasPrefix(stripped, "*"):
			token := stripped
			if f := strings.Fields(stripped); len(f) > 0 {
				token = f[0]
			}
			blocks = append(blocks, KeywordBlock{
				Keyword:    strings.ToUpper(token),
				RawKeyword: token,
				LineNumber: i,
			})
		case strings.HasPrefix(stripped, "$"):
			if n := len(blocks); n > 0 {
				blocks[n-1].Comments = append(blocks[n-1].Comments, LineEntry{i, line})
			}
		default:
			if n := len(blocks); n > 0 {
				blocks[n-1].DataLines = append(blocks[n-1].DataLines, LineEntry{i, line})
			}
		}
	}
	return blocks
}

func parseKeyfile(path string) ([]KeywordBlock, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	// Python opens with errors="replace"; Go's []byte→string keeps invalid
	// bytes as-is, which is close enough for these ASCII fixed-width decks.
	return parseKeyfileText(string(b)), nil
}

func togglePlural(s string) string {
	if strings.HasSuffix(s, "S") {
		return s[:len(s)-1]
	}
	return s + "S"
}

// findYaml resolves a *KEYWORD to a YAML path. Order: exact; singular/plural
// toggle of the whole name; then progressively shorter _-prefixes, each
// singular+plural. Mirrors parse_keyfile.find_yaml.
func findYaml(keyword, yamlDir string) (string, bool) {
	name := strings.ToUpper(strings.TrimLeft(keyword, "*"))

	tryStem := func(stem string) (string, bool) {
		p := filepath.Join(yamlDir, stem+".yaml")
		if _, err := os.Stat(p); err == nil {
			return p, true
		}
		return "", false
	}

	for _, stem := range []string{name, togglePlural(name)} {
		if p, ok := tryStem(stem); ok {
			return p, true
		}
	}

	parts := strings.Split(name, "_")
	for len(parts) > 1 {
		parts = parts[:len(parts)-1]
		stem := strings.Join(parts, "_")
		if p, ok := tryStem(stem); ok {
			return p, true
		}
		if p, ok := tryStem(togglePlural(stem)); ok {
			return p, true
		}
	}
	return "", false
}

// deckTitle: first data line of the *TITLE block, trimmed, or "".
func deckTitle(blocks []KeywordBlock) string {
	for _, b := range blocks {
		if b.Keyword == "*TITLE" && len(b.DataLines) > 0 {
			return strings.TrimSpace(b.DataLines[0].Text)
		}
	}
	return ""
}
