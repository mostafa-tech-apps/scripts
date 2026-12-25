package bench;

import java.util.Map;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@SpringBootApplication
@RestController
public class Application {

    record Item(Integer id, String name, int price) {}

    private final JdbcTemplate jdbc;

    Application(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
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
    ResponseEntity<Item> get(@PathVariable int id) {
        var rows = jdbc.query("SELECT id, name, price FROM items WHERE id = ?",
                (rs, n) -> new Item(rs.getInt(1), rs.getString(2), rs.getInt(3)), id);
        return rows.isEmpty() ? ResponseEntity.notFound().build() : ResponseEntity.ok(rows.get(0));
    }

    @PostMapping("/items")
    ResponseEntity<Item> create(@RequestBody Item item) {
        Integer id = jdbc.queryForObject("INSERT INTO items (name, price) VALUES (?, ?) RETURNING id",
                Integer.class, item.name(), item.price());
        return ResponseEntity.status(HttpStatus.CREATED).body(new Item(id, item.name(), item.price()));
    }
}
