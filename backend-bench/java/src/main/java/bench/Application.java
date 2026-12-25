package bench;

import java.time.Duration;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

import tools.jackson.databind.json.JsonMapper;

@SpringBootApplication
@RestController
public class Application {

    record Item(Integer id, String name, int price) {}

    private final JdbcTemplate jdbc;

    private final StringRedisTemplate redis;
    private final JsonMapper mapper;
    private final boolean cached;

    Application(JdbcTemplate jdbc, StringRedisTemplate redis, JsonMapper mapper,
            @Value("${REDIS_HOST:}") String redisHost) {
        this.jdbc = jdbc;
        this.redis = redis;
        this.mapper = mapper;
        this.cached = !redisHost.isEmpty(); // cache is on only when REDIS_HOST is set
    }

    private static ResponseEntity<String> rawJson(String body) {
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON).body(body);
    }

    public static void main(String[] args) {
        SpringApplication.run(Application.class, args);
    }

    static int countPrimes(int limit) {
        boolean[] composite = new boolean[limit + 1];
        int count = 0;
        for (int i = 2; i <= limit; i++) {
            if (composite[i]) {
                continue;
            }
            count++;
            for (long j = (long) i * i; j <= limit; j += i) {
                composite[(int) j] = true;
            }
        }
        return count;
    }

    @GetMapping("/json")
    Map<String, String> json() {
        return Map.of("message", "Hello, World!");
    }

    @GetMapping("/cpu")
    Map<String, Integer> cpu() {
        return Map.of("primes", countPrimes(100_000));
    }

    @GetMapping("/items/{id}")
    ResponseEntity<?> get(@PathVariable int id) {
        String key = "item:" + id;
        if (cached) {
            String hit = redis.opsForValue().get(key);
            if (hit != null) {
                return rawJson(hit);
            }
        }
        var rows = jdbc.query("SELECT id, name, price FROM items WHERE id = ?",
                (rs, n) -> new Item(rs.getInt(1), rs.getString(2), rs.getInt(3)), id);
        if (rows.isEmpty()) {
            return ResponseEntity.notFound().build();
        }
        if (!cached) {
            return ResponseEntity.ok(rows.get(0));
        }
        String body = mapper.writeValueAsString(rows.get(0));
        redis.opsForValue().set(key, body, Duration.ofSeconds(60));
        return rawJson(body);
    }

    @PostMapping("/items")
    ResponseEntity<Item> create(@RequestBody Item item) {
        Integer id = jdbc.queryForObject("INSERT INTO items (name, price) VALUES (?, ?) RETURNING id",
                Integer.class, item.name(), item.price());
        return ResponseEntity.status(HttpStatus.CREATED).body(new Item(id, item.name(), item.price()));
    }
}
