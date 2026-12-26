import ProductList from './ProductList';
import { products } from './data';

export const dynamic = 'force-dynamic'; // render on every request, like the other app

export default function Home() {
  return (
    <main>
      <h1>Products</h1>
      <ProductList products={products} />
    </main>
  );
}
