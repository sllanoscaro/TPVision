import { apiRequest, query } from './api'

export type Product = {
  id: number
  brand: string
  weight_kg: number
  unit_price: number
  /** "Pellet Sur 15 kg" */
  label: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export type ProductInput = Pick<Product, 'brand' | 'weight_kg' | 'unit_price'> & { is_active?: boolean }

const URL = '/api/products/'

export function listProducts(params: { active?: boolean } = {}) {
  return apiRequest<Product[]>(URL + query({ active: params.active }))
}

export function createProduct(input: ProductInput) {
  return apiRequest<Product>(URL, { method: 'POST', body: input })
}

export function updateProduct(id: number, changes: Partial<ProductInput>) {
  return apiRequest<Product>(`${URL}${id}/`, { method: 'PATCH', body: changes })
}

export function deleteProduct(id: number) {
  return apiRequest<void>(`${URL}${id}/`, { method: 'DELETE' })
}
