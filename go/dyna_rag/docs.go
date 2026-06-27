// YAML keyword docs: loading + building the embeddable text.
//
// buildDocText is a faithful port of rag.py::build_doc_text (and matches the
// Rust docs.rs) so fastembed produces vectors consistent with the corpus.
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

type cardField struct {
	Name string `yaml:"name"`
}
type card struct {
	Fields []cardField `yaml:"fields"`
}

// rawDoc captures only the fields buildDocText needs.
type rawDoc struct {
	Keyword  string        `yaml:"keyword"`
	Category string        `yaml:"category"`
	Purpose  string        `yaml:"purpose"`
	Remarks  string        `yaml:"remarks"`
	Related  []string      `yaml:"related"`
	Notes    string        `yaml:"notes"`
	Cards    []card        `yaml:"cards"`
	Pages    []interface{} `yaml:"pages"`
}

type keywordDoc struct {
	filename string
	keyword  string
	category string
	pages    string
	raw      rawDoc
}

// truncateChars mirrors Python's s[:n] (rune/char based, not bytes).
func truncateChars(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n])
}

func fieldNames(d *rawDoc) []string {
	var names []string
	for _, c := range d.Cards {
		for _, f := range c.Fields {
			if f.Name != "" {
				names = append(names, f.Name)
			}
		}
	}
	return names
}

func pagesString(d *rawDoc) string {
	parts := make([]string, 0, len(d.Pages))
	for _, p := range d.Pages {
		parts = append(parts, fmt.Sprintf("%v", p))
	}
	return strings.Join(parts, ",")
}

// buildDocText: faithful port of rag.py::build_doc_text. Joined with '\n'.
func buildDocText(d *rawDoc) string {
	var parts []string
	parts = append(parts, fmt.Sprintf("%s (category: %s)", d.Keyword, d.Category))

	if p := strings.TrimSpace(d.Purpose); p != "" {
		parts = append(parts, "Purpose: "+p)
	}
	if r := strings.TrimSpace(d.Remarks); r != "" {
		parts = append(parts, "Remarks: "+truncateChars(r, 1500))
	}
	if len(d.Related) > 0 {
		parts = append(parts, "Related: "+strings.Join(d.Related, ", "))
	}
	if fn := fieldNames(d); len(fn) > 0 {
		parts = append(parts, "Fields: "+strings.Join(fn, " "))
	}
	if n := strings.TrimSpace(d.Notes); n != "" {
		parts = append(parts, "Notes: "+n)
	}
	return strings.Join(parts, "\n")
}

// loadCorpus loads every *.yaml in yamlDir, sorted by filename then keyword.
func loadCorpus(yamlDir string) ([]keywordDoc, error) {
	entries, err := os.ReadDir(yamlDir)
	if err != nil {
		return nil, err
	}
	var docs []keywordDoc
	for _, e := range entries {
		if e.IsDir() || !strings.HasSuffix(e.Name(), ".yaml") {
			continue
		}
		b, err := os.ReadFile(filepath.Join(yamlDir, e.Name()))
		if err != nil {
			return nil, err
		}
		var rd rawDoc
		if err := yaml.Unmarshal(b, &rd); err != nil {
			fmt.Fprintf(os.Stderr, "  skipping %s: %v\n", e.Name(), err)
			continue
		}
		if rd.Keyword == "" {
			continue
		}
		docs = append(docs, keywordDoc{
			filename: e.Name(),
			keyword:  rd.Keyword,
			category: rd.Category,
			pages:    pagesString(&rd),
			raw:      rd,
		})
	}
	sort.Slice(docs, func(i, j int) bool {
		if docs[i].filename != docs[j].filename {
			return docs[i].filename < docs[j].filename
		}
		return docs[i].keyword < docs[j].keyword
	})
	return docs, nil
}
