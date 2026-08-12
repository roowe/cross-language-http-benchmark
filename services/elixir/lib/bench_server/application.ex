defmodule BenchServer.Application do
  use Application

  @impl true
  def start(_type, _args) do
    config = BenchServer.Config.load!()
    BenchServer.Workload.initialize(config)

    children = [
      {Bandit, plug: BenchServer.Router, scheme: :http, port: config.port, ip: {0, 0, 0, 0}}
    ]

    Supervisor.start_link(children, strategy: :one_for_one, name: BenchServer.Supervisor)
  end
end
