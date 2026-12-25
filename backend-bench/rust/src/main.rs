use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    routing::{get, post},
};
use deadpool_postgres::{Manager, Pool};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use tokio_postgres::NoTls;

#[derive(Serialize)]
struct Item {
    id: i32,
    name: String,
    price: i32,
}

#[derive(Deserialize)]
struct NewItem {
    name: String,
    price: i32,
}

fn count_primes(limit: usize) -> usize {
    let mut composite = vec![false; limit + 1];
    let mut count = 0;
    for i in 2..=limit {
        if composite[i] {
            continue;
        }
        count += 1;
        let mut j = i * i;
        while j <= limit {
            composite[j] = true;
            j += i;
        }
    }
    count
}

fn internal<E>(_: E) -> StatusCode {
    StatusCode::INTERNAL_SERVER_ERROR
}

async fn hello() -> Json<Value> {
    Json(json!({ "message": "Hello, World!" }))
}

async fn cpu() -> Json<Value> {
    Json(json!({ "primes": count_primes(std::hint::black_box(100_000)) }))
}

async fn get_item(State(pool): State<Pool>, Path(id): Path<i32>) -> Result<Json<Item>, StatusCode> {
    let client = pool.get().await.map_err(internal)?;
    let stmt = client
        .prepare_cached("SELECT id, name, price FROM items WHERE id = $1")
        .await
        .map_err(internal)?;
    let row = client
        .query_opt(&stmt, &[&id])
        .await
        .map_err(internal)?
        .ok_or(StatusCode::NOT_FOUND)?;
    Ok(Json(Item {
        id: row.get(0),
        name: row.get(1),
        price: row.get(2),
    }))
}

async fn create_item(
    State(pool): State<Pool>,
    Json(new): Json<NewItem>,
) -> Result<(StatusCode, Json<Item>), StatusCode> {
    let client = pool.get().await.map_err(internal)?;
    let stmt = client
        .prepare_cached("INSERT INTO items (name, price) VALUES ($1, $2) RETURNING id")
        .await
        .map_err(internal)?;
    let row = client
        .query_one(&stmt, &[&new.name, &new.price])
        .await
        .map_err(internal)?;
    let item = Item {
        id: row.get(0),
        name: new.name,
        price: new.price,
    };
    Ok((StatusCode::CREATED, Json(item)))
}

#[tokio::main]
async fn main() {
    let cfg: tokio_postgres::Config = std::env::var("DATABASE_URL")
        .expect("DATABASE_URL")
        .parse()
        .expect("invalid DATABASE_URL");
    let pool = Pool::builder(Manager::new(cfg, NoTls))
        .max_size(20)
        .build()
        .expect("pool");

    let app = Router::new()
        .route("/json", get(hello))
        .route("/cpu", get(cpu))
        .route("/items/{id}", get(get_item))
        .route("/items", post(create_item))
        .with_state(pool);

    let socket = tokio::net::TcpSocket::new_v4().expect("socket");
    socket.set_reuseaddr(true).expect("reuseaddr");
    socket.bind("0.0.0.0:8080".parse().unwrap()).expect("bind");
    let listener = socket.listen(4096).expect("listen");
    axum::serve(listener, app).await.expect("serve");
}
