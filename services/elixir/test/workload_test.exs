defmodule BenchServer.WorkloadTest do
  use ExUnit.Case, async: true
  import Plug.Test

  test "hash chain matches the SHA-256 test vector" do
    assert Base.encode16(BenchServer.Workload.hash_chain("hello world", 1), case: :lower) ==
             "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"
  end

  test "benchmark route follows the response contract" do
    BenchServer.Workload.initialize(%BenchServer.Config{
      port: 8080,
      workload: "empty",
      wait_ms: 0,
      hash_iterations: 1
    })

    conn =
      conn(:get, "/bench")
      |> BenchServer.Router.call([])

    assert conn.status == 200
    assert Plug.Conn.get_resp_header(conn, "content-type") == ["text/plain; charset=utf-8"]
    assert conn.resp_body == "hello world\n"
  end
end
