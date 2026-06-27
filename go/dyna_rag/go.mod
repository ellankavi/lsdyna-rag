module dyna_rag

go 1.21

// Direct all-MiniLM-L6-v2 embedder (no fastembed-go — it uses CLS pooling,
// incompatible with the Rust/Chroma mean-pooled vectors). Needs the
// onnxruntime shared library at runtime (brew install onnxruntime).
// Run `go mod tidy` to fill in the indirect dependencies.
require (
	github.com/sugarme/tokenizer v0.2.3-0.20230829214935-448e79b1ed65
	github.com/yalue/onnxruntime_go v1.7.0
	gopkg.in/yaml.v3 v3.0.1
)

require (
	github.com/emirpasic/gods v1.12.0 // indirect
	github.com/mitchellh/colorstring v0.0.0-20190213212951-d06e56a500db // indirect
	github.com/rivo/uniseg v0.1.0 // indirect
	github.com/schollz/progressbar/v2 v2.15.0 // indirect
	github.com/sugarme/regexpset v0.0.0-20200920021344-4d4ec8eaf93c // indirect
	golang.org/x/text v0.10.0 // indirect
)
