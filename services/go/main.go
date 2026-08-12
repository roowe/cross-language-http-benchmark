package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"errors"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"time"
)

const (
	contentType = "text/plain; charset=utf-8"
	healthBody  = "ok\n"
	benchBody   = "hello world\n"
)

type workloadMode string

const (
	modeEmpty workloadMode = "empty"
	modeWait  workloadMode = "wait"
	modeHash  workloadMode = "hash"
)

type workload struct {
	mode           workloadMode
	wait           time.Duration
	hashIterations int
	expectedHash   [sha256.Size]byte
}

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}

func run() error {
	port, err := nonNegativeEnv("PORT", 8080)
	if err != nil || port == 0 || port > 65535 {
		return fmt.Errorf("invalid PORT: must be between 1 and 65535")
	}

	w, err := loadWorkload()
	if err != nil {
		return err
	}

	server := &http.Server{
		Addr:              ":" + strconv.Itoa(port),
		Handler:           newHandler(w),
		ReadHeaderTimeout: 5 * time.Second,
	}

	log.Printf("go net/http listening on %s with workload=%s", server.Addr, w.mode)
	return server.ListenAndServe()
}

func loadWorkload() (workload, error) {
	mode := workloadMode(envOrDefault("BENCH_WORKLOAD", string(modeEmpty)))
	waitMS, err := nonNegativeEnv("BENCH_WAIT_MS", 10)
	if err != nil {
		return workload{}, err
	}
	hashIterations, err := nonNegativeEnv("BENCH_HASH_ITERATIONS", 1000)
	if err != nil {
		return workload{}, err
	}

	w := workload{
		mode:           mode,
		wait:           time.Duration(waitMS) * time.Millisecond,
		hashIterations: hashIterations,
	}

	switch mode {
	case modeEmpty, modeWait:
		return w, nil
	case modeHash:
		if hashIterations == 0 {
			return workload{}, errors.New("BENCH_HASH_ITERATIONS must be greater than zero for hash workload")
		}
		w.expectedHash = hashChain([]byte("hello world"), hashIterations)
		return w, nil
	default:
		return workload{}, fmt.Errorf("BENCH_WORKLOAD must be empty, wait, or hash; got %q", mode)
	}
}

func newHandler(w workload) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(writer http.ResponseWriter, request *http.Request) {
		if request.Method != http.MethodGet {
			http.NotFound(writer, request)
			return
		}
		writeText(writer, http.StatusOK, healthBody)
	})
	mux.HandleFunc("/bench", func(writer http.ResponseWriter, request *http.Request) {
		if request.Method != http.MethodGet {
			http.NotFound(writer, request)
			return
		}
		if !w.execute() {
			writeText(writer, http.StatusInternalServerError, "workload verification failed\n")
			return
		}
		writeText(writer, http.StatusOK, benchBody)
	})
	return mux
}

func (w workload) execute() bool {
	switch w.mode {
	case modeEmpty:
		return true
	case modeWait:
		time.Sleep(w.wait)
		return true
	case modeHash:
		actual := hashChain([]byte("hello world"), w.hashIterations)
		return subtle.ConstantTimeCompare(actual[:], w.expectedHash[:]) == 1
	default:
		return false
	}
}

func hashChain(seed []byte, iterations int) [sha256.Size]byte {
	state := sha256.Sum256(seed)
	for range iterations - 1 {
		state = sha256.Sum256(state[:])
	}
	return state
}

func writeText(writer http.ResponseWriter, status int, body string) {
	writer.Header().Set("Content-Type", contentType)
	writer.WriteHeader(status)
	_, _ = writer.Write([]byte(body))
}

func nonNegativeEnv(name string, fallback int) (int, error) {
	value := envOrDefault(name, strconv.Itoa(fallback))
	parsed, err := strconv.Atoi(value)
	if err != nil || parsed < 0 {
		return 0, fmt.Errorf("%s must be a non-negative integer; got %q", name, value)
	}
	return parsed, nil
}

func envOrDefault(name, fallback string) string {
	if value, ok := os.LookupEnv(name); ok {
		return value
	}
	return fallback
}
