using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Server.Kestrel.Transport.Sockets;
using Npgsql;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.SetMinimumLevel(LogLevel.Warning);
builder.WebHost.ConfigureKestrel(o => o.ListenAnyIP(8080));
builder.Services.Configure<SocketTransportOptions>(o => o.Backlog = 4096);
builder.Services.AddSingleton(NpgsqlDataSource.Create(Environment.GetEnvironmentVariable("DATABASE_URL")!));
builder.Services.AddControllers();

var app = builder.Build();
app.MapControllers();
app.Run();

public record Message(string message);
public record Primes(int primes);
public record Item(int Id, string Name, int Price);
public record NewItem(string Name, int Price);

[ApiController]
public class AppController(NpgsqlDataSource db) : ControllerBase
{
    [HttpGet("/json")]
    public Message Json() => new("Hello, World!");

    [HttpGet("/cpu")]
    public Primes Cpu() => new(CountPrimes(100_000));

    [HttpGet("/items/{id:int}")]
    public async Task<ActionResult<Item>> Get(int id)
    {
        await using var cmd = db.CreateCommand("SELECT id, name, price FROM items WHERE id = $1");
        cmd.Parameters.Add(new NpgsqlParameter<int> { TypedValue = id });
        await using var reader = await cmd.ExecuteReaderAsync();
        if (!await reader.ReadAsync()) return NotFound();
        return new Item(reader.GetInt32(0), reader.GetString(1), reader.GetInt32(2));
    }

    [HttpPost("/items")]
    public async Task<ActionResult<Item>> Create(NewItem item)
    {
        await using var cmd = db.CreateCommand("INSERT INTO items (name, price) VALUES ($1, $2) RETURNING id");
        cmd.Parameters.Add(new NpgsqlParameter<string> { TypedValue = item.Name });
        cmd.Parameters.Add(new NpgsqlParameter<int> { TypedValue = item.Price });
        var id = (int)(await cmd.ExecuteScalarAsync())!;
        return StatusCode(201, new Item(id, item.Name, item.Price));
    }

    private static int CountPrimes(int limit)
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
}
