import { Link, createFileRoute } from '@tanstack/react-router';
import { createServerFn } from '@tanstack/react-start';
import { useState } from 'react';
import { products } from '../data';

const getProducts = createServerFn().handler(() => products);

export const Route = createFileRoute('/')({
  loader: () => getProducts(),
  component: Home,
});

function Home() {
  const all = Route.useLoaderData();
  const [query, setQuery] = useState('');
  const shown = all.filter((p) => p.name.toLowerCase().includes(query.toLowerCase()));
  return (
    <main>
      <h1>Products</h1>
      <input placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} />
      <ul>
        {shown.map((p) => (
          <li key={p.id}>
            <Link to="/products/$id" params={{ id: String(p.id) }} preload={false}>{p.name}</Link> - {p.price} EGP
          </li>
        ))}
      </ul>
    </main>
  );
}
