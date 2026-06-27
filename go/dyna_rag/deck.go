// High-level deck wrapper — parse once, expose title / validate.
// Mirrors deck.py / deck.rs (LLM-facing methods come in Phase 3).
package main

type Deck struct {
	Path    string
	Blocks  []KeywordBlock
	YamlDir string
}

func LoadDeck(path, yamlDir string) (*Deck, error) {
	blocks, err := parseKeyfile(path)
	if err != nil {
		return nil, err
	}
	return &Deck{Path: path, Blocks: blocks, YamlDir: yamlDir}, nil
}

func (d *Deck) Title() string { return deckTitle(d.Blocks) }

func (d *Deck) Validate() []Issue { return validateBlocks(d.Blocks, d.YamlDir) }
