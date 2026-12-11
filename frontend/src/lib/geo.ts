import { ApiError, ServerUnavailableError, apiRequest } from './api'
import type { Commune } from './customers'

/** Estado de la ubicación de una dirección (cliente o pedido). */
export type LocationStatus = 'LOCATED' | 'PENDING'

/** Campos de ubicación que devuelve el backend para un cliente o un pedido. */
export type Located = {
  latitude: string | null
  longitude: string | null
  formatted_address: string | null
  location_status: LocationStatus
}

/** Dirección tal como la interpretó Google, con el token para confirmarla al guardar. */
export type LocationPreview = {
  formatted_address: string
  latitude: string
  longitude: string
  maps_url: string
  /** Firmado por el backend; vale 30 minutos y solo para esta dirección y comuna. */
  location_token: string
}

export type PreviewFailureCode = 'NOT_FOUND' | 'OTHER_COMMUNE' | 'UNAVAILABLE'

export type PreviewResult =
  | { ok: true; preview: LocationPreview }
  | { ok: false; code: PreviewFailureCode; message: string }

export const UNAVAILABLE_MESSAGE =
  'No se pudo consultar la ubicación en Google. Puedes guardar la dirección con ubicación pendiente y corregirla más tarde.'

/** Datos para guardar la ubicación: el token de una previsualización confirmada, o pendiente. */
export type LocationInput = { location_token?: string; location_pending?: true }

/**
 * Ubica una dirección sin guardarla (`POST /api/geo/preview/`).
 * - 422: Google no la encontró (`NOT_FOUND`) o la ubicó en otra comuna (`OTHER_COMMUNE`).
 * - 503 o sin conexión: `UNAVAILABLE`. El servidor responde 503 si Google no responde.
 */
export async function previewLocation(address: string, commune: Commune): Promise<PreviewResult> {
  try {
    const preview = await apiRequest<LocationPreview>('/api/geo/preview/', {
      method: 'POST',
      body: { address: address.trim(), commune },
    })
    return { ok: true, preview }
  } catch (failure) {
    if (failure instanceof ServerUnavailableError) {
      return { ok: false, code: 'UNAVAILABLE', message: UNAVAILABLE_MESSAGE }
    }
    if (failure instanceof ApiError && failure.status === 422) {
      const code = failure.code === 'OTHER_COMMUNE' ? 'OTHER_COMMUNE' : 'NOT_FOUND'
      return { ok: false, code, message: failure.message }
    }
    throw failure
  }
}
