use std::{env, error::Error, io, net::SocketAddr, sync::Arc, time::Duration};

use axum::{
    Router,
    extract::State,
    http::{Method, StatusCode, header},
    response::{IntoResponse, Response},
    routing::any,
};
use sha2::{Digest, Sha256};

const CONTENT_TYPE: &str = "text/plain; charset=utf-8";
const HEALTH_BODY: &str = "ok\n";
const BENCH_BODY: &str = "hello world\n";

#[derive(Clone, Copy, Debug)]
enum Workload {
    Empty,
    Wait(Duration),
    Hash {
        iterations: usize,
        expected: [u8; 32],
    },
}

#[derive(Clone, Copy)]
struct AppState {
    workload: Workload,
}

#[tokio::main]
async fn main() {
    if let Err(error) = run().await {
        eprintln!("{error}");
        std::process::exit(1);
    }
}

async fn run() -> Result<(), Box<dyn Error>> {
    let port = non_negative_env("PORT", 8080)?;
    if port == 0 || port > u16::MAX as usize {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "PORT must be between 1 and 65535",
        )
        .into());
    }

    let state = Arc::new(AppState {
        workload: load_workload()?,
    });
    let app = Router::new()
        .route("/health", any(health))
        .route("/bench", any(bench))
        .with_state(state);

    let address = SocketAddr::from(([0, 0, 0, 0], port as u16));
    let listener = tokio::net::TcpListener::bind(address).await?;
    println!("rust axum listening on {address}");
    axum::serve(listener, app).await?;
    Ok(())
}

fn load_workload() -> Result<Workload, io::Error> {
    let mode = env::var("BENCH_WORKLOAD").unwrap_or_else(|_| "empty".to_owned());
    match mode.as_str() {
        "empty" => Ok(Workload::Empty),
        "wait" => {
            let milliseconds = non_negative_env("BENCH_WAIT_MS", 10)?;
            Ok(Workload::Wait(Duration::from_millis(milliseconds as u64)))
        }
        "hash" => {
            let iterations = non_negative_env("BENCH_HASH_ITERATIONS", 1000)?;
            if iterations == 0 {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "BENCH_HASH_ITERATIONS must be greater than zero for hash workload",
                ));
            }
            Ok(Workload::Hash {
                iterations,
                expected: hash_chain(b"hello world", iterations),
            })
        }
        _ => Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            format!("BENCH_WORKLOAD must be empty, wait, or hash; got {mode:?}"),
        )),
    }
}

async fn health(method: Method) -> Response {
    if method != Method::GET {
        return StatusCode::NOT_FOUND.into_response();
    }
    text_response(StatusCode::OK, HEALTH_BODY)
}

async fn bench(method: Method, State(state): State<Arc<AppState>>) -> Response {
    if method != Method::GET {
        return StatusCode::NOT_FOUND.into_response();
    }
    if !state.workload.execute().await {
        return text_response(
            StatusCode::INTERNAL_SERVER_ERROR,
            "workload verification failed\n",
        );
    }
    text_response(StatusCode::OK, BENCH_BODY)
}

impl Workload {
    async fn execute(self) -> bool {
        match self {
            Self::Empty => true,
            Self::Wait(duration) => {
                tokio::time::sleep(duration).await;
                true
            }
            Self::Hash {
                iterations,
                expected,
            } => hash_chain(b"hello world", iterations) == expected,
        }
    }
}

fn hash_chain(seed: &[u8], iterations: usize) -> [u8; 32] {
    let mut state: [u8; 32] = Sha256::digest(seed).into();
    for _ in 1..iterations {
        state = Sha256::digest(state).into();
    }
    state
}

fn text_response(status: StatusCode, body: &'static str) -> Response {
    (status, [(header::CONTENT_TYPE, CONTENT_TYPE)], body).into_response()
}

fn non_negative_env(name: &str, fallback: usize) -> Result<usize, io::Error> {
    let value = env::var(name).unwrap_or_else(|_| fallback.to_string());
    value.parse::<usize>().map_err(|_| {
        io::Error::new(
            io::ErrorKind::InvalidInput,
            format!("{name} must be a non-negative integer; got {value:?}"),
        )
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hash_chain_matches_sha256_vector() {
        let actual = hash_chain(b"hello world", 1);
        let expected = [
            0xb9, 0x4d, 0x27, 0xb9, 0x93, 0x4d, 0x3e, 0x08, 0xa5, 0x2e, 0x52, 0xd7, 0xda, 0x7d,
            0xab, 0xfa, 0xc4, 0x84, 0xef, 0xe3, 0x7a, 0x53, 0x80, 0xee, 0x90, 0x88, 0xf7, 0xac,
            0xe2, 0xef, 0xcd, 0xe9,
        ];
        assert_eq!(actual, expected);
    }
}
