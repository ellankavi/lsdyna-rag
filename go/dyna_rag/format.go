// Deck formatter — faithful port of format_deck.py (mirrors format.rs).
package main

import (
	"os"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"
)

const defaultWidth = 10

func charLen(s string) int { return utf8.RuneCountInString(s) }

func ljust(s string, n int) string {
	l := charLen(s)
	if l >= n {
		return s
	}
	return s + strings.Repeat(" ", n-l)
}

func rjust(s string, n int) string {
	l := charLen(s)
	if l >= n {
		return s
	}
	return strings.Repeat(" ", n-l) + s
}

// fortranWidth: E20.0->20, I8->8, A16->16. Letters E F G I A L.
func fortranWidth(t string) (int, bool) {
	t = strings.TrimSpace(t)
	if t == "" {
		return 0, false
	}
	first := unicode.ToUpper(rune(t[0]))
	switch first {
	case 'E', 'F', 'G', 'I', 'A', 'L':
	default:
		return 0, false
	}
	digits := ""
	for _, c := range t[1:] {
		if c >= '0' && c <= '9' {
			digits += string(c)
		} else {
			break
		}
	}
	if digits == "" {
		return 0, false
	}
	n, err := strconv.Atoi(digits)
	if err != nil {
		return 0, false
	}
	return n, true
}

func fieldsOf(card map[string]interface{}) []map[string]interface{} {
	raw, ok := asSlice(card["fields"])
	if !ok {
		return nil
	}
	out := make([]map[string]interface{}, 0, len(raw))
	for _, fr := range raw {
		if fm, ok := asMap(fr); ok {
			out = append(out, fm)
		} else {
			out = append(out, map[string]interface{}{})
		}
	}
	return out
}

// data field width: Fortran width if the type has one, else the width attr.
func fieldWidthFmt(f map[string]interface{}) int {
	if w, ok := fortranWidth(fieldStr(f, "type")); ok {
		return w
	}
	return fieldWidth(f)
}

func cardWidths(card map[string]interface{}) []int {
	fs := fieldsOf(card)
	out := make([]int, len(fs))
	for i, f := range fs {
		out[i] = fieldWidthFmt(f)
	}
	return out
}

func cardHeaderWidths(card map[string]interface{}) []int {
	fs := fieldsOf(card)
	out := make([]int, len(fs))
	for i, f := range fs {
		out[i] = fieldWidth(f) // nominal width attr only
	}
	return out
}

func cardTypes(card map[string]interface{}) []string {
	fs := fieldsOf(card)
	out := make([]string, len(fs))
	for i, f := range fs {
		out[i] = strings.ToUpper(fieldStr(f, "type"))
	}
	return out
}

func realignData(line string, widths []int, types []string) string {
	if len(widths) == 0 || len(types) == 0 || strings.TrimSpace(line) == "" {
		return line
	}
	if strings.Contains(line, ",") {
		return line
	}
	for _, t := range types {
		if strings.Contains(t, "C") {
			return line
		}
	}

	total := 0
	for _, w := range widths {
		total += w
	}
	if charLen(line) <= total {
		chars := []rune(ljust(line, total))
		pos := 0
		sliceOk := true
		for _, w := range widths {
			seg := chars[pos : pos+w]
			pos += w
			segStr := string(seg)
			stripped := strings.TrimSpace(segStr)
			if stripped == "" {
				continue
			}
			if strings.IndexFunc(stripped, unicode.IsSpace) >= 0 {
				sliceOk = false
				break
			}
			if seg[w-1] == ' ' {
				sliceOk = false
				break
			}
		}
		if sliceOk {
			return line
		}
	}

	tokens := strings.Fields(line)
	if len(tokens) == 0 || len(tokens) > len(widths) {
		return line
	}
	var b strings.Builder
	for i, tok := range tokens {
		b.WriteString(rjust(tok, widths[i]))
	}
	return b.String()
}

func realignHeader(line string, widths []int) string {
	body := strings.TrimLeftFunc(line, unicode.IsSpace)
	if !strings.HasPrefix(body, "$#") {
		return line
	}
	labels := strings.Fields(body[2:])
	if len(labels) == 0 {
		return line
	}
	w0 := defaultWidth - 2
	if len(widths) > 0 {
		w0 = widths[0] - 2
	}
	if w0 < 0 {
		w0 = 0
	}
	var parts strings.Builder
	parts.WriteString("$#" + rjust(labels[0], w0))
	for i := 1; i < len(labels); i++ {
		w := defaultWidth
		if i < len(widths) {
			w = widths[i]
		}
		parts.WriteString(rjust(labels[i], w))
	}
	return parts.String()
}

func matchCard(n int, cards []map[string]interface{}, start int) int {
	for i := start; i < len(cards); i++ {
		if len(fieldsOf(cards[i])) == n {
			return i
		}
	}
	return -1
}

func cardsOf(doc interface{}, found bool) []map[string]interface{} {
	if !found {
		return nil
	}
	m, ok := asMap(doc)
	if !ok {
		return nil
	}
	raw, ok := asSlice(m["cards"])
	if !ok {
		return nil
	}
	out := make([]map[string]interface{}, 0, len(raw))
	for _, cr := range raw {
		if cm, ok := asMap(cr); ok {
			out = append(out, cm)
		} else {
			out = append(out, map[string]interface{}{})
		}
	}
	return out
}

func formatDeckText(rawText, yamlDir string) string {
	eol := "\n"
	if strings.Contains(rawText, "\r\n") {
		eol = "\r\n"
	}
	normalized := strings.ReplaceAll(rawText, "\r\n", "\n")
	lines := strings.Split(normalized, "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}

	out := make([]string, 0, len(lines))
	var cards []map[string]interface{}
	active := -1
	nextSearch := 0

	for _, raw := range lines {
		stripped := strings.TrimLeftFunc(raw, unicode.IsSpace)

		switch {
		case strings.HasPrefix(stripped, "*"):
			kw := stripped
			if f := strings.Fields(stripped); len(f) > 0 {
				kw = strings.ToUpper(f[0])
			}
			doc, found := loadDoc(kw, yamlDir)
			cards = cardsOf(doc, found)
			if len(cards) > 0 {
				active = 0
			} else {
				active = -1
			}
			nextSearch = 0
			out = append(out, raw)

		case strings.HasPrefix(stripped, "$#"):
			labels := strings.Fields(stripped[2:])
			m := -1
			if len(labels) > 0 {
				m = matchCard(len(labels), cards, nextSearch)
			}
			if m >= 0 {
				widths := cardHeaderWidths(cards[m])
				if len(widths) > 0 {
					out = append(out, realignHeader(raw, widths))
					active = m
					nextSearch = m + 1
					continue
				}
			}
			out = append(out, raw)

		case strings.HasPrefix(stripped, "$"):
			out = append(out, raw)

		default:
			if active >= 0 {
				out = append(out, realignData(raw, cardWidths(cards[active]), cardTypes(cards[active])))
			} else {
				out = append(out, raw)
			}
		}
	}

	return strings.Join(out, eol) + eol
}

func formatDeck(path, yamlDir string) (string, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	return formatDeckText(string(b), yamlDir), nil
}
