package bench;

import java.sql.SQLException;
import java.util.Map;
import java.util.Optional;

import javax.sql.DataSource;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;

import io.quarkus.redis.datasource.RedisDataSource;
import io.quarkus.redis.datasource.value.SetArgs;
import io.quarkus.redis.datasource.value.ValueCommands;
import io.smallrye.common.annotation.RunOnVirtualThread;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.Response;

import org.eclipse.microprofile.config.inject.ConfigProperty;

@Path("/")
@Produces(MediaType.APPLICATION_JSON)
@RunOnVirtualThread
public class AppResource {

    public record Item(Integer id, String name, int price) {}

    private final DataSource db;
    private final ObjectMapper mapper;
    private final ValueCommands<String, String> cache; // null unless REDIS_HOST is set

    AppResource(DataSource db, ObjectMapper mapper, RedisDataSource redis,
            @ConfigProperty(name = "REDIS_HOST") Optional<String> redisHost) {
        this.db = db;
        this.mapper = mapper;
        this.cache = redisHost.isPresent() ? redis.value(String.class) : null;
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

    @GET
    @Path("json")
    public Map<String, String> json() {
        return Map.of("message", "Hello, World!");
    }

    @GET
    @Path("cpu")
    public Map<String, Integer> cpu() {
        return Map.of("primes", countPrimes(100_000));
    }

    @GET
    @Path("items/{id}")
    public Response get(@PathParam("id") int id) throws SQLException, JsonProcessingException {
        String key = "item:" + id;
        if (cache != null) {
            String hit = cache.get(key);
            if (hit != null) {
                return Response.ok(hit, MediaType.APPLICATION_JSON).build();
            }
        }
        Item item = null;
        try (var c = db.getConnection();
                var s = c.prepareStatement("SELECT id, name, price FROM items WHERE id = ?")) {
            s.setInt(1, id);
            try (var rs = s.executeQuery()) {
                if (rs.next()) {
                    item = new Item(rs.getInt(1), rs.getString(2), rs.getInt(3));
                }
            }
        }
        if (item == null) {
            return Response.status(Response.Status.NOT_FOUND).build();
        }
        if (cache == null) {
            return Response.ok(item).build();
        }
        String body = mapper.writeValueAsString(item);
        cache.set(key, body, new SetArgs().ex(60));
        return Response.ok(body, MediaType.APPLICATION_JSON).build();
    }

    @POST
    @Path("items")
    public Response create(Item item) throws SQLException {
        try (var c = db.getConnection();
                var s = c.prepareStatement("INSERT INTO items (name, price) VALUES (?, ?) RETURNING id")) {
            s.setString(1, item.name());
            s.setInt(2, item.price());
            try (var rs = s.executeQuery()) {
                rs.next();
                return Response.status(Response.Status.CREATED)
                        .entity(new Item(rs.getInt(1), item.name(), item.price())).build();
            }
        }
    }
}
