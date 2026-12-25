using System.Text.Json;
using Microsoft.AspNetCore.Server.Kestrel.Transport.Sockets;
using Npgsql;
using StackExchange.Redis;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.SetMinimumLevel(LogLevel.Warning);
builder.WebHost.ConfigureKestrel(o => o.ListenAnyIP(8080));
builder.Services.Configure<SocketTransportOptions>(o => o.Backlog = 4096);

var db = NpgsqlDataSource.Create(Environment.GetEnvironmentVariable("DATABASE_URL")!);
// The cache is on only when REDIS_HOST is set.
var redisHost = Environment.GetEnvironmentVariable("REDIS_HOST");
IDatabase? cache = redisHost is null ? null : ConnectionMultiplexer.Connect(redisHost).GetDatabase();
var app = builder.Build();

app.MapGet("/json", () => new Message("Hello, World!"));
app.MapGet("/cpu", () => new Primes(CountPrimes(100_000)));

app.MapGet("/items/{id:int}", async (int id) =>
{
    var key = $"item:{id}";
    if (cache is not null)
    {
        var hit = await cache.StringGetAsync(key);
        if (hit.HasValue) return Results.Bytes((byte[])hit!, "application/json");
    }
    await using var cmd = db.CreateCommand("SELECT id, name, price FROM items WHERE id = $1");
    cmd.Parameters.Add(new NpgsqlParameter<int> { TypedValue = id });
    await using var reader = await cmd.ExecuteReaderAsync();
    if (!await reader.ReadAsync()) return Results.NotFound();
    var item = new Item(reader.GetInt32(0), reader.GetString(1), reader.GetInt32(2));
    if (cache is null) return Results.Ok(item);
    var body = JsonSerializer.SerializeToUtf8Bytes(item, JsonSerializerOptions.Web);
    await cache.StringSetAsync(key, body, TimeSpan.FromSeconds(60));
    return Results.Bytes(body, "application/json");
});

app.MapPost("/items", async (NewItem item) =>
{
    await using var cmd = db.CreateCommand("INSERT INTO items (name, price) VALUES ($1, $2) RETURNING id");
    cmd.Parameters.Add(new NpgsqlParameter<string> { TypedValue = item.Name });
    cmd.Parameters.Add(new NpgsqlParameter<int> { TypedValue = item.Price });
    var id = (int)(await cmd.ExecuteScalarAsync())!;
    return Results.Json(new Item(id, item.Name, item.Price), statusCode: 201);
});

app.Run();

static int CountPrimes(int limit)
{
    var composite = new bool[limit + 1];
    var count = 0;
    for (var i = 2; i <= limit; i++)
    {
        if (composite[i]) continue;
        count++;
        for (var j = (long)i * i; j <= limit; j += i) composite[j] = true;
    }
    return count;
}

record Message(string message);
record Primes(int primes);
record Item(int Id, string Name, int Price);
record NewItem(string Name, int Price);
