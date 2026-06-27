// Deck validator — faithful port of validate_deck.py (mirrors validate.rs).
package main

import (
	"fmt"
	"os"
	"strconv"
	"strings"

	"gopkg.in/yaml.v3"
)

const defaultFieldWidth = 10

// Issue is one validation finding.
type Issue struct {
	Severity string `json:"severity"`
	Line     int    `json:"line"`
	Keyword  string `json:"keyword"`
	Message  string `json:"message"`
}

func (i Issue) display() string {
	tag := "W"
	if i.Severity == "error" {
		tag = "E"
	}
	return fmt.Sprintf("  [%s] line %5d  %-35s %s", tag, i.Line, i.Keyword, i.Message)
}

// pyRepr mimics Python repr() of a string for "got {s!r}" messages.
func pyRepr(s string) string {
	quote := byte('\'')
	if strings.Contains(s, "'") && !strings.Contains(s, "\"") {
		quote = '"'
	}
	var b strings.Builder
	b.WriteByte(quote)
	for _, r := range s {
		switch r {
		case '\\':
			b.WriteString("\\\\")
		case '\n':
			b.WriteString("\\n")
		case '\r':
			b.WriteString("\\r")
		case '\t':
			b.WriteString("\\t")
		case rune(quote):
			b.WriteByte('\\')
			b.WriteRune(r)
		default:
			b.WriteRune(r)
		}
	}
	b.WriteByte(quote)
	return b.String()
}

func isInteger(s string) bool {
	i := 0
	if i < len(s) && (s[i] == '+' || s[i] == '-') {
		i++
	}
	if i == len(s) {
		return false
	}
	for ; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

// isFloat matches [+-]?(\d+\.?\d*|\.\d+)([eE]?[+-]?\d+)? anchored, accepting
// LS-DYNA compact floats like 7.85000-9 (exponent with no E).
func isFloat(s string) bool {
	n := len(s)
	i := 0
	digit := func() bool { return i < n && s[i] >= '0' && s[i] <= '9' }
	if i < n && (s[i] == '+' || s[i] == '-') {
		i++
	}
	mantStart := i
	if i < n && s[i] == '.' {
		i++
		d0 := i
		for digit() {
			i++
		}
		if i == d0 {
			return false
		}
	} else {
		d0 := i
		for digit() {
			i++
		}
		if i == d0 {
			return false
		}
		if i < n && s[i] == '.' {
			i++
			for digit() {
				i++
			}
		}
	}
	if i == mantStart {
		return false
	}
	if i < n {
		if s[i] == 'e' || s[i] == 'E' {
			i++
		}
		if i < n && (s[i] == '+' || s[i] == '-') {
			i++
		}
		e0 := i
		for digit() {
			i++
		}
		if i == e0 {
			return false
		}
	}
	return i == n
}

func checkValue(raw, ftype string) (string, bool) {
	s := strings.TrimSpace(raw)
	if s == "" || strings.HasPrefix(s, "&") {
		return "", false
	}
	switch strings.ToUpper(ftype) {
	case "I":
		if !isInteger(s) {
			return fmt.Sprintf("expected integer, got %s", pyRepr(s)), true
		}
	case "F":
		if !isFloat(s) {
			return fmt.Sprintf("expected float, got %s", pyRepr(s)), true
		}
	}
	return "", false
}

func asMap(v interface{}) (map[string]interface{}, bool) {
	m, ok := v.(map[string]interface{})
	return m, ok
}
func asSlice(v interface{}) ([]interface{}, bool) {
	s, ok := v.([]interface{})
	return s, ok
}

func fieldStr(f map[string]interface{}, key string) string {
	if s, ok := f[key].(string); ok {
		return s
	}
	return ""
}

// fieldPyval mirrors Python f"{f.get(key)}": "None" when absent or null.
func fieldPyval(f map[string]interface{}, key string) string {
	v, present := f[key]
	if !present || v == nil {
		return "None"
	}
	switch t := v.(type) {
	case string:
		return t
	case bool:
		if t {
			return "True"
		}
		return "False"
	case int:
		return strconv.Itoa(t)
	case int64:
		return strconv.FormatInt(t, 10)
	case float64:
		return strconv.FormatFloat(t, 'g', -1, 64)
	default:
		return fmt.Sprintf("%v", t)
	}
}

func fieldWidth(f map[string]interface{}) int {
	switch v := f["width"].(type) {
	case int:
		return v
	case int64:
		return int(v)
	case float64:
		return int(v)
	case string:
		if n, err := strconv.Atoi(v); err == nil {
			return n
		}
	}
	return defaultFieldWidth
}

func splitFixed(line string, widths []int) []string {
	chars := []rune(line)
	out := make([]string, 0, len(widths))
	pos := 0
	for _, w := range widths {
		start := pos
		if start > len(chars) {
			start = len(chars)
		}
		end := pos + w
		if end > len(chars) {
			end = len(chars)
		}
		out = append(out, string(chars[start:end]))
		pos += w
	}
	return out
}

// loadDoc loads the YAML doc for a keyword. Returns (doc, pathFound).
func loadDoc(keyword, yamlDir string) (interface{}, bool) {
	path, ok := findYaml(keyword, yamlDir)
	if !ok {
		return nil, false
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, true // path found but unreadable -> falsy doc
	}
	var doc interface{}
	if err := yaml.Unmarshal(b, &doc); err != nil {
		return nil, true
	}
	return normalizeYAML(doc), true
}

// normalizeYAML converts yaml.v3's map[interface{}]interface{} (if any) into
// map[string]interface{} recursively so our string-key lookups work.
func normalizeYAML(v interface{}) interface{} {
	switch t := v.(type) {
	case map[string]interface{}:
		for k, val := range t {
			t[k] = normalizeYAML(val)
		}
		return t
	case map[interface{}]interface{}:
		m := make(map[string]interface{}, len(t))
		for k, val := range t {
			m[fmt.Sprintf("%v", k)] = normalizeYAML(val)
		}
		return m
	case []interface{}:
		for i, val := range t {
			t[i] = normalizeYAML(val)
		}
		return t
	default:
		return v
	}
}

func isFalsyDoc(doc interface{}, pathFound bool) bool {
	if !pathFound || doc == nil {
		return true
	}
	if m, ok := doc.(map[string]interface{}); ok {
		return len(m) == 0
	}
	return false
}

func validateBlock(blk KeywordBlock, doc interface{}, pathFound bool) []Issue {
	var issues []Issue
	if isFalsyDoc(doc, pathFound) {
		issues = append(issues, Issue{"error", blk.LineNumber, blk.Keyword,
			"no matching YAML found in knowledge base"})
		return issues
	}
	m, _ := asMap(doc)
	cards, ok := asSlice(m["cards"])
	if !ok || len(cards) == 0 {
		return issues
	}
	firstCard, _ := asMap(cards[0])
	fieldsRaw, ok := asSlice(firstCard["fields"])
	if !ok || len(fieldsRaw) == 0 || len(blk.DataLines) == 0 {
		return issues
	}
	fields := make([]map[string]interface{}, len(fieldsRaw))
	widths := make([]int, len(fieldsRaw))
	for i, fr := range fieldsRaw {
		fm, _ := asMap(fr)
		fields[i] = fm
		widths[i] = fieldWidth(fm)
	}
	nExpected := len(fields)

	skipPrefix := 0
	kw := strings.ToUpper(blk.Keyword)
	for _, suffix := range []string{"_TITLE", "_ID"} {
		if strings.HasSuffix(kw, suffix) {
			skipPrefix++
			kw = kw[:len(kw)-len(suffix)]
		}
	}
	if len(blk.DataLines) <= skipPrefix {
		return issues
	}
	entry := blk.DataLines[skipPrefix]
	lineNo, line := entry.Line, entry.Text

	if strings.Contains(line, ",") {
		rawParts := strings.Split(line, ",")
		parts := make([]string, len(rawParts))
		for i, p := range rawParts {
			parts[i] = strings.TrimSpace(p)
		}
		if len(parts) < nExpected {
			issues = append(issues, Issue{"warn", lineNo, blk.Keyword,
				fmt.Sprintf("free-format card has %d value(s), schema expects %d", len(parts), nExpected)})
		}
		n := len(fields)
		if len(parts) < n {
			n = len(parts)
		}
		for i := 0; i < n; i++ {
			if e, bad := checkValue(parts[i], fieldStr(fields[i], "type")); bad {
				issues = append(issues, Issue{"error", lineNo, blk.Keyword,
					fmt.Sprintf("field %s (%s): %s", fieldPyval(fields[i], "name"), fieldPyval(fields[i], "type"), e)})
			}
		}
		return issues
	}

	chunks := splitFixed(line, widths)
	for i := range fields {
		if e, bad := checkValue(chunks[i], fieldStr(fields[i], "type")); bad {
			issues = append(issues, Issue{"error", lineNo, blk.Keyword,
				fmt.Sprintf("field %s (%s): %s", fieldPyval(fields[i], "name"), fieldPyval(fields[i], "type"), e)})
		}
	}
	return issues
}

func validateBlocks(blocks []KeywordBlock, yamlDir string) []Issue {
	var issues []Issue
	for _, blk := range blocks {
		if skipSet[blk.Keyword] {
			continue
		}
		doc, found := loadDoc(blk.Keyword, yamlDir)
		issues = append(issues, validateBlock(blk, doc, found)...)
	}
	return issues
}
