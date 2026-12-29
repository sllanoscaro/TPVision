import { ApiError, apiRequest, query } from './api'

/** Bolsas de un producto. En bodega y disponible pueden ser negativos. */
export type StockLevel = {
  product_id: number
  in_warehouse: number
  /** Bolsas de pedidos Confirmados y Reprogramados. */
  committed: number
  available: number
  /** Bolsas que salieron de bodega (pedidos En reparto, Entregados y Finalizados). */
  dispatched: number
}

type MovementBase = {
  id: number
  /** "AAAA-MM-DD": llegada del cargamento o día del ajuste. */
  date: string
  created_at: string
  voided_at: string | null
}

export type ShipmentMovement = MovementBase & {
  type: 'shipment'
  lines: { product_id: number; product: string; quantity: number }[]
  bags: number
  /** Ya se avisó a los clientes de este cargamento. */
  has_notices: boolean
}

export type AdjustmentMovement = MovementBase & {
  type: 'adjustment'
  product_id: number
  product: string
  counted: number
  expected: number
  difference: number
  note: string
}

export type Movement = ShipmentMovement | AdjustmentMovement

export type MovementsPage = { results: Movement[]; has_more: boolean }

export type ShipmentInput = { arrival_date: string; lines: { product: number; quantity: number }[] }

/** `expected`: lo que el administrador vio en bodega al contar. */
export type CountInput = { product: number; counted: number; expected: number; note: string }

export type InventoryConflictCode = 'stock_changed' | 'count_matches' | 'already_voided'

/** 409 de una operación de inventario. */
export class InventoryConflict extends ApiError {
  readonly code: InventoryConflictCode | (string & {})
  /** Con `stock_changed`: el valor en bodega actual. */
  readonly inWarehouse?: number

  constructor(error: ApiError) {
    super(error.status, error.message, { code: error.code, fieldErrors: error.fieldErrors, body: error.body })
    this.name = 'InventoryConflict'
    this.code = error.code ?? 'conflict'
    const value = (error.body as { in_warehouse?: unknown } | null)?.in_warehouse
    if (typeof value === 'number') this.inWarehouse = value
  }
}

type Init = Parameters<typeof apiRequest>[1]

async function inventoryRequest<T>(url: string, init?: Init): Promise<T> {
  try {
    return await apiRequest<T>(url, init)
  } catch (failure) {
    if (failure instanceof ApiError && failure.status === 409) throw new InventoryConflict(failure)
    throw failure
  }
}

const URL = '/api/inventory/'

export function getStock() {
  return inventoryRequest<StockLevel[]>(`${URL}stock/`)
}

export function registerShipment(input: ShipmentInput) {
  return inventoryRequest<ShipmentMovement>(`${URL}shipments/`, { method: 'POST', body: input })
}

/** Rechaza con `InventoryConflict` (`already_voided`) si ya estaba anulado. */
export function voidShipment(id: number) {
  return inventoryRequest<ShipmentMovement>(`${URL}shipments/${id}/void/`, { method: 'POST' })
}

/** Rechaza con `InventoryConflict`: `stock_changed` (con `inWarehouse`) o `count_matches`. */
export function registerCount(input: CountInput) {
  return inventoryRequest<AdjustmentMovement>(`${URL}adjustments/`, { method: 'POST', body: input })
}

export function voidAdjustment(id: number) {
  return inventoryRequest<AdjustmentMovement>(`${URL}adjustments/${id}/void/`, { method: 'POST' })
}

export const MOVEMENTS_PAGE = 20

export function listMovements({ offset = 0, limit = MOVEMENTS_PAGE }: { offset?: number; limit?: number } = {}) {
  return inventoryRequest<MovementsPage>(`${URL}movements/${query({ limit, offset })}`)
}

/** Índice de stock por producto. */
export function stockByProduct(levels: StockLevel[]): Map<number, StockLevel> {
  return new Map(levels.map((level) => [level.product_id, level]))
}
