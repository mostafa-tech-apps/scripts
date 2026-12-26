import { products } from '../../data';

export const dynamic = 'force-static';
export const revalidate = 60;

export function GET() {
  return Response.json(products);
}
