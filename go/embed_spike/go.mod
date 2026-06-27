module embed_spike

go 1.21

// Run `go mod tidy` to resolve the exact version. fastembed-go wraps
// onnxruntime_go and needs the onnxruntime shared library available at
// runtime (see README.md).
require github.com/anush008/fastembed-go v1.0.0
