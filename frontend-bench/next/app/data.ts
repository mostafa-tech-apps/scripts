export type Product = { id: number; name: string; price: number; description: string };

export const products: Product[] = Array.from({ length: 100 }, (_, i) => ({
  id: i + 1,
  name: `Product ${i + 1}`,
  price: ((i + 1) * 37) % 1000,
  description: `Description of product ${i + 1}, long enough to look like real content on the page.`,
}));
