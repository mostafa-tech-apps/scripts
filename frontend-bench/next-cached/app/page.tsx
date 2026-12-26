import ProductList from './ProductList';
import { products } from './data';

export const revalidate = 60; // prerendered, then regenerated at most once a minute

export default function Home() {
  return (
    <main>
      <h1>Products</h1>
      <ProductList products={products} />
    </main>
  );
}
