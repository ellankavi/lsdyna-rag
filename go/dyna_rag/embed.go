// Direct all-MiniLM-L6-v2 embedder on onnxruntime_go + sugarme/tokenizer.
//
// We do NOT use fastembed-go: it pools the [CLS] token only and adds a
// nonstandard epsilon in normalization, producing a different vector space
// than Rust's fastembed / the original Chroma build. This implementation uses
// proper attention-masked MEAN pooling + standard L2 normalization, matching
// Rust so the two ports share one vectors.bin.
//
// NOTE on truncation/padding: we do NOT use the tokenizer's WithTruncation /
// WithPadding. That code path crashes (nil deref in TruncateEncodings) on the
// HF MiniLM tokenizer.json. Instead we tokenize plainly (special tokens added
// by the post-processor) and truncate + pad the id/mask/type arrays ourselves.
package main

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"

	"github.com/sugarme/tokenizer"
	"github.com/sugarme/tokenizer/pretrained"
	ort "github.com/yalue/onnxruntime_go"
)

const embedDim = 384

type Embedder struct {
	tk        *tokenizer.Tokenizer
	modelFile string
	maxLen    int
	padID     int
}

// loadTokenizer loads the tokenizer and the pad token id from config.json.
// It deliberately does NOT set truncation or padding (see file header).
func loadTokenizer(modelDir string) (*tokenizer.Tokenizer, int, error) {
	tk, err := pretrained.FromFile(filepath.Join(modelDir, "tokenizer.json"))
	if err != nil {
		return nil, 0, err
	}
	// CRITICAL: tokenizer.json carries its own truncation/padding config, which
	// pretrained.FromFile applies. The library's TruncateEncodings crashes
	// (nil deref on the missing pair encoding) for single sequences that need
	// truncation. Clear both so PostProcess skips that path — we truncate and
	// pad ourselves in embedBatch.
	tk.WithTruncation(nil)
	tk.WithPadding(nil)
	b, err := os.ReadFile(filepath.Join(modelDir, "config.json"))
	if err != nil {
		return nil, 0, err
	}
	var config map[string]interface{}
	if err := json.Unmarshal(b, &config); err != nil {
		return nil, 0, err
	}
	padID := 0
	if v, ok := config["pad_token_id"].(float64); ok {
		padID = int(v)
	}
	return tk, padID, nil
}

// NewEmbedder loads the tokenizer and initializes the onnxruntime environment.
func NewEmbedder(modelDir string, maxLen int) (*Embedder, error) {
	if p := onnxLibPath(); p != "" {
		ort.SetSharedLibraryPath(p)
	} else {
		fmt.Fprintln(os.Stderr,
			"warning: onnxruntime library not found; install it (brew install onnxruntime) "+
				"or set ONNXRUNTIME_LIB_PATH")
	}
	if !ort.IsInitialized() {
		if err := ort.InitializeEnvironment(); err != nil {
			return nil, err
		}
	}
	tk, padID, err := loadTokenizer(modelDir)
	if err != nil {
		return nil, err
	}
	return &Embedder{
		tk:        tk,
		modelFile: filepath.Join(modelDir, "model.onnx"),
		maxLen:    maxLen,
		padID:     padID,
	}, nil
}

func (e *Embedder) Destroy() { _ = ort.DestroyEnvironment() }

// embedBatch tokenizes, manually truncates/pads, runs the model, mean-pools.
func (e *Embedder) embedBatch(texts []string) ([][]float32, error) {
	encInputs := make([]tokenizer.EncodeInput, len(texts))
	for i, v := range texts {
		encInputs[i] = tokenizer.NewSingleEncodeInput(tokenizer.NewInputSequence(v))
	}
	encs, err := e.tk.EncodeBatch(encInputs, true) // true => add [CLS]/[SEP]
	if err != nil {
		return nil, err
	}

	n := len(encs)
	// Truncate each sequence to maxLen and find the batch's longest.
	tIds := make([][]int, n)
	tMask := make([][]int, n)
	tType := make([][]int, n)
	seqLen := 0
	for i, enc := range encs {
		ids := enc.GetIds()
		mask := enc.GetAttentionMask()
		typ := enc.GetTypeIds()
		if len(ids) > e.maxLen {
			ids = ids[:e.maxLen]
			mask = mask[:e.maxLen]
			typ = typ[:e.maxLen]
		}
		tIds[i], tMask[i], tType[i] = ids, mask, typ
		if len(ids) > seqLen {
			seqLen = len(ids)
		}
	}

	// Flatten with right-padding to seqLen.
	idsFlat := make([]int64, n*seqLen)
	maskFlat := make([]int64, n*seqLen)
	typeFlat := make([]int64, n*seqLen)
	for i := 0; i < n; i++ {
		for t := 0; t < seqLen; t++ {
			idx := i*seqLen + t
			if t < len(tIds[i]) {
				idsFlat[idx] = int64(tIds[i][t])
				maskFlat[idx] = int64(tMask[i][t])
				typeFlat[idx] = int64(tType[i][t])
			} else {
				idsFlat[idx] = int64(e.padID)
				maskFlat[idx] = 0
				typeFlat[idx] = 0
			}
		}
	}

	inShape := ort.NewShape(int64(n), int64(seqLen))
	tensorID, err := ort.NewTensor(inShape, idsFlat)
	if err != nil {
		return nil, err
	}
	defer tensorID.Destroy()
	tensorMask, err := ort.NewTensor(inShape, maskFlat)
	if err != nil {
		return nil, err
	}
	defer tensorMask.Destroy()
	tensorType, err := ort.NewTensor(inShape, typeFlat)
	if err != nil {
		return nil, err
	}
	defer tensorType.Destroy()

	outShape := ort.NewShape(int64(n), int64(seqLen), int64(embedDim))
	outTensor, err := ort.NewEmptyTensor[float32](outShape)
	if err != nil {
		return nil, err
	}
	defer outTensor.Destroy()

	session, err := ort.NewAdvancedSession(
		e.modelFile,
		[]string{"input_ids", "attention_mask", "token_type_ids"},
		[]string{"last_hidden_state"},
		[]ort.ArbitraryTensor{tensorID, tensorMask, tensorType},
		[]ort.ArbitraryTensor{outTensor},
		nil,
	)
	if err != nil {
		return nil, err
	}
	defer session.Destroy()
	if err := session.Run(); err != nil {
		return nil, err
	}

	data := outTensor.GetData() // flat n*seqLen*embedDim
	out := make([][]float32, n)
	for i := 0; i < n; i++ {
		vec := make([]float32, embedDim)
		var count float32
		for t := 0; t < seqLen; t++ {
			if maskFlat[i*seqLen+t] == 0 {
				continue // skip padding (attention-masked mean pooling)
			}
			count++
			base := (i*seqLen + t) * embedDim
			for d := 0; d < embedDim; d++ {
				vec[d] += data[base+d]
			}
		}
		if count == 0 {
			count = 1
		}
		var norm float64
		for d := 0; d < embedDim; d++ {
			vec[d] /= count
			norm += float64(vec[d]) * float64(vec[d])
		}
		norm = math.Sqrt(norm)
		if norm == 0 {
			norm = 1
		}
		for d := 0; d < embedDim; d++ {
			vec[d] = float32(float64(vec[d]) / norm)
		}
		out[i] = vec
	}
	return out, nil
}

// Embed processes texts in sequential batches (one ORT session at a time keeps
// peak memory low, mirroring the Rust BATCH).
func (e *Embedder) Embed(texts []string, batchSize int) ([][]float32, error) {
	if batchSize <= 0 {
		batchSize = 16
	}
	out := make([][]float32, 0, len(texts))
	for i := 0; i < len(texts); i += batchSize {
		end := i + batchSize
		if end > len(texts) {
			end = len(texts)
		}
		b, err := e.embedBatch(texts[i:end])
		if err != nil {
			return nil, err
		}
		out = append(out, b...)
	}
	return out, nil
}
