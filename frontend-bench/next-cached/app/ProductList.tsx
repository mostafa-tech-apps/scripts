'use client';
import Link from 'next/link';
import { useState } from 'react';
import type { Product } from './data';

export default function ProductList({ products }: { products: Product[] }) {
  const [query, setQuery] = useState('');
  const shown = products.filter((p) => p.name.toLowerCase().includes(query.toLowerCase()));
  return (
    <>
      <input placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} />
      <ul>
        {shown.map((p) => (
          <li key={p.id}>
            <Link href={`/products/${p.id}`} prefetch={false}>{p.name}</Link> - {p.price} EGP
          </li>
        ))}
      </ul>
    </>
  );
}
