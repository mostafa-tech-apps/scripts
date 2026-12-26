import Link from 'next/link';
import { notFound } from 'next/navigation';
import { products } from '../../data';

export const dynamic = 'force-dynamic';

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const product = products.find((p) => p.id === Number(id));
  if (!product) notFound();
  return (
    <main>
      <Link href="/" prefetch={false}>Back</Link>
      <h1>{product.name}</h1>
      <p>{product.price} EGP</p>
      <p>{product.description}</p>
    </main>
  );
}
