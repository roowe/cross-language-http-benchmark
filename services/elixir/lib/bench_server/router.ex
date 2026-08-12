defmodule BenchServer.Router do
  use Plug.Router

  @content_type "text/plain; charset=utf-8"

  plug(:match)
  plug(:dispatch)

  get "/health" do
    text(conn, 200, "ok\n")
  end

  get "/bench" do
    if BenchServer.Workload.execute() do
      text(conn, 200, "hello world\n")
    else
      text(conn, 500, "workload verification failed\n")
    end
  end

  match _ do
    text(conn, 404, "")
  end

  defp text(conn, status, body) do
    conn
    |> Plug.Conn.put_resp_header("content-type", @content_type)
    |> Plug.Conn.send_resp(status, body)
  end
end
