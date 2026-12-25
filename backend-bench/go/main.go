package main

import (
	"context"
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"os"
	"strconv"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/redis/go-redis/v9"
)

type item struct {
	ID    int    `json:"id"`
	Name  string `json:"name"`
	Price int    `json:"price"`
}

func countPrimes(limit int) int {
	composite := make([]bool, limit+1)
	count := 0
	for i := 2; i <= limit; i++ {
		if composite[i] {
			continue
		}
		count++
		for j := i * i; j <= limit; j += i {
			composite[j] = true
		}
	}
	return count
}

func main() {
	cfg, err := pgxpool.ParseConfig(os.Getenv("DATABASE_URL"))
	if err != nil {
		log.Fatal(err)
	}
	cfg.MaxConns = 20
	db, err := pgxpool.NewWithConfig(context.Background(), cfg)
	if err != nil {
		log.Fatal(err)
	}

	// The cache is on only when REDIS_HOST is set.
	var cache *redis.Client
	if host := os.Getenv("REDIS_HOST"); host != "" {
		cache = redis.NewClient(&redis.Options{Addr: host + ":6379"})
	}

	gin.SetMode(gin.ReleaseMode)
	r := gin.New()
	r.Use(gin.Recovery())

	r.GET("/json", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"message": "Hello, World!"})
	})
	r.GET("/cpu", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"primes": countPrimes(100000)})
	})
	r.GET("/items/:id", func(c *gin.Context) {
		id, err := strconv.Atoi(c.Param("id"))
		if err != nil {
			c.Status(http.StatusBadRequest)
			return
		}
		key := "item:" + strconv.Itoa(id)
		if cache != nil {
			if b, err := cache.Get(c.Request.Context(), key).Bytes(); err == nil {
				c.Data(http.StatusOK, "application/json; charset=utf-8", b)
				return
			}
		}
		var it item
		err = db.QueryRow(c.Request.Context(), "SELECT id, name, price FROM items WHERE id = $1", id).
			Scan(&it.ID, &it.Name, &it.Price)
		switch {
		case errors.Is(err, pgx.ErrNoRows):
			c.Status(http.StatusNotFound)
		case err != nil:
			c.Status(http.StatusInternalServerError)
		default:
			if cache != nil {
				if b, err := json.Marshal(it); err == nil {
					cache.Set(c.Request.Context(), key, b, time.Minute)
				}
			}
			c.JSON(http.StatusOK, it)
		}
	})
	r.POST("/items", func(c *gin.Context) {
		var it item
		if err := c.ShouldBindJSON(&it); err != nil {
			c.Status(http.StatusBadRequest)
			return
		}
		err := db.QueryRow(c.Request.Context(), "INSERT INTO items (name, price) VALUES ($1, $2) RETURNING id", it.Name, it.Price).
			Scan(&it.ID)
		if err != nil {
			c.Status(http.StatusInternalServerError)
			return
		}
		c.JSON(http.StatusCreated, it)
	})

	log.Fatal(r.Run(":8080"))
}
