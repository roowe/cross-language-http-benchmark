defmodule BenchServer.MixProject do
  use Mix.Project

  def project do
    [
      app: :bench_server,
      version: "0.1.0",
      elixir: "~> 1.20",
      start_permanent: Mix.env() == :prod,
      deps: deps()
    ]
  end

  def application do
    [
      extra_applications: [:crypto, :logger],
      mod: {BenchServer.Application, []}
    ]
  end

  defp deps do
    [
      {:bandit, "== 1.12.4"},
      {:plug, "== 1.20.3"}
    ]
  end
end
