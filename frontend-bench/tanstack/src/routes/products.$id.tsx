import { Link, createFileRoute, notFound } from '@tanstack/react-router';
import { createServerFn } from '@tanstack/react-start';
import { products } from '../data';

const getProduct = createServerFn()
  .validator((id: string) => id)
  .handler(({ data }) => products.find((p) => p.id === Number(data)) ?? null);

export const Route = createFileRoute('/products/$id')({
  loader: async ({ params }) => {
    const product = await getProduct({ data: params.id });
    if (!product) throw notFound();
    return product;
  },
  component: ProductPage,
});

function ProductPage() {
  const product = Route.useLoaderData();
  return (
    <main>
      <Link to="/" preload={false}>Back</Link>
      <h1>{product.name}</h1>
      <p>{product.price} EGP</p>
      <p>{product.description}</p>
    </main>
  );
}
