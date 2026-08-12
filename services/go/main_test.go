package main

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestHashChainKnownVector(t *testing.T) {
	got := hashChain([]byte("hello world"), 1)
	const want = "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
	if formatted := fmtHash(got); formatted != want {
		t.Fatalf("hash mismatch: got %s, want %s", formatted, want)
	}
}

func TestBenchContract(t *testing.T) {
	recorder := httptest.NewRecorder()
	request := httptest.NewRequest(http.MethodGet, "/bench", nil)
	newHandler(workload{mode: modeEmpty}).ServeHTTP(recorder, request)

	if recorder.Code != http.StatusOK {
		t.Fatalf("status: got %d, want %d", recorder.Code, http.StatusOK)
	}
	if got := recorder.Header().Get("Content-Type"); got != contentType {
		t.Fatalf("content type: got %q, want %q", got, contentType)
	}
	if got := recorder.Body.String(); got != benchBody {
		t.Fatalf("body: got %q, want %q", got, benchBody)
	}
}

func fmtHash(hash [32]byte) string {
	const digits = "0123456789abcdef"
	encoded := make([]byte, len(hash)*2)
	for i, b := range hash {
		encoded[i*2] = digits[b>>4]
		encoded[i*2+1] = digits[b&0x0f]
	}
	return string(encoded)
}
