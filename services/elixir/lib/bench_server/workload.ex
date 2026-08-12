defmodule BenchServer.Workload do
  @key {__MODULE__, :config}
  @seed "hello world"

  def initialize(%BenchServer.Config{workload: "empty"}) do
    :persistent_term.put(@key, :empty)
  end

  def initialize(%BenchServer.Config{workload: "wait", wait_ms: wait_ms}) do
    :persistent_term.put(@key, {:wait, wait_ms})
  end

  def initialize(%BenchServer.Config{workload: "hash", hash_iterations: iterations}) do
    expected = hash_chain(@seed, iterations)
    :persistent_term.put(@key, {:hash, iterations, expected})
  end

  def execute do
    case :persistent_term.get(@key) do
      :empty -> true
      {:wait, wait_ms} -> wait(wait_ms)
      {:hash, iterations, expected} -> hash_chain(@seed, iterations) == expected
    end
  end

  @doc false
  def hash_chain(seed, iterations) when is_binary(seed) and iterations > 0 do
    Enum.reduce(1..iterations, seed, fn _, state ->
      :crypto.hash(:sha256, state)
    end)
  end

  defp wait(wait_ms) do
    Process.sleep(wait_ms)
    true
  end
end
