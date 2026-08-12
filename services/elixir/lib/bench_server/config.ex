defmodule BenchServer.Config do
  @enforce_keys [:port, :workload, :wait_ms, :hash_iterations]
  defstruct [:port, :workload, :wait_ms, :hash_iterations]

  def load! do
    port = non_negative_integer!("PORT", 8080)

    if port == 0 or port > 65_535 do
      raise ArgumentError, "PORT must be between 1 and 65535"
    end

    workload = System.get_env("BENCH_WORKLOAD", "empty")

    unless workload in ["empty", "wait", "hash"] do
      raise ArgumentError,
            "BENCH_WORKLOAD must be empty, wait, or hash; got #{inspect(workload)}"
    end

    hash_iterations = non_negative_integer!("BENCH_HASH_ITERATIONS", 1000)

    if workload == "hash" and hash_iterations == 0 do
      raise ArgumentError,
            "BENCH_HASH_ITERATIONS must be greater than zero for hash workload"
    end

    %__MODULE__{
      port: port,
      workload: workload,
      wait_ms: non_negative_integer!("BENCH_WAIT_MS", 10),
      hash_iterations: hash_iterations
    }
  end

  defp non_negative_integer!(name, fallback) do
    value = System.get_env(name, Integer.to_string(fallback))

    case Integer.parse(value) do
      {integer, ""} when integer >= 0 -> integer
      _ -> raise ArgumentError, "#{name} must be a non-negative integer; got #{inspect(value)}"
    end
  end
end
