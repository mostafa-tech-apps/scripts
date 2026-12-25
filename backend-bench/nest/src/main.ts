import 'reflect-metadata';
import cluster from 'node:cluster';
import {
  Body, Controller, Get, Module, NotFoundException, Param, ParseIntPipe, Post, Res,
} from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { Redis } from 'ioredis';
import { Pool } from 'pg';

// One process per CPU, as in a normal production deployment. The 20 DB
// connections are split between the workers.
const workers = Number(process.env.WEB_CONCURRENCY ?? 2);
const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
  max: Math.floor(20 / workers),
});

// The cache is on only when REDIS_HOST is set.
const cache = process.env.REDIS_HOST && !(cluster.isPrimary && workers > 1)
  ? new Redis({ host: process.env.REDIS_HOST })
  : undefined;

function countPrimes(limit: number): number {
  const composite = new Uint8Array(limit + 1);
  let count = 0;
  for (let i = 2; i <= limit; i++) {
    if (composite[i]) continue;
    count++;
    for (let j = i * i; j <= limit; j += i) composite[j] = 1;
  }
  return count;
}

@Controller()
class AppController {
  @Get('json')
  json() {
    return { message: 'Hello, World!' };
  }

  @Get('cpu')
  cpu() {
    return { primes: countPrimes(100_000) };
  }

  @Get('items/:id')
  async get(
    @Param('id', ParseIntPipe) id: number,
    @Res({ passthrough: true }) res: { type(t: string): void },
  ) {
    const key = `item:${id}`;
    const hit = await cache?.get(key);
    if (hit) {
      res.type('application/json');
      return hit;
    }
    const { rows } = await pool.query({
      name: 'get-item',
      text: 'SELECT id, name, price FROM items WHERE id = $1',
      values: [id],
    });
    if (rows.length === 0) throw new NotFoundException();
    await cache?.set(key, JSON.stringify(rows[0]), 'EX', 60);
    return rows[0];
  }

  @Post('items')
  async create(@Body() body: { name: string; price: number }) {
    const { rows } = await pool.query({
      name: 'create-item',
      text: 'INSERT INTO items (name, price) VALUES ($1, $2) RETURNING id',
      values: [body.name, body.price],
    });
    return { id: rows[0].id, name: body.name, price: body.price };
  }
}

@Module({ controllers: [AppController] })
class AppModule {}

async function serve() {
  const app = await NestFactory.create(AppModule, { logger: ['error'] });
  await app.init();
  app.getHttpServer().listen(8080, '0.0.0.0', 4096);
}

if (cluster.isPrimary && workers > 1) {
  for (let i = 0; i < workers; i++) cluster.fork();
  cluster.on('exit', () => process.exit(1));
} else {
  void serve();
}
