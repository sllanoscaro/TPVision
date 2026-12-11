import type { Commune } from './customers'
import type { LocationInput, LocationPreview } from './geo'

/**
 * Decisión del administrador sobre la ubicación de una dirección: la confirmó
 * (con el token de la previsualización) o eligió guardarla pendiente. Vale solo
 * para la dirección y la comuna con que se tomó.
 */
export type LocationDecision =
  | { kind: 'confirmed'; address: string; commune: Commune; preview: LocationPreview }
  | { kind: 'pending'; address: string; commune: Commune }

/** La decisión, si corresponde a la dirección y la comuna actuales del formulario. */
export function currentDecision(
  decision: LocationDecision | null,
  address: string,
  commune: Commune | '',
): LocationDecision | null {
  if (!decision || decision.address !== address.trim() || decision.commune !== commune) return null
  return decision
}

/** Lo que se envía al backend para guardar la ubicación. */
export function locationInput(decision: LocationDecision): LocationInput {
  return decision.kind === 'confirmed'
    ? { location_token: decision.preview.location_token }
    : { location_pending: true }
}

export const CONFIRM_REQUIRED = 'Previsualiza y confirma la ubicación, o guárdala con ubicación pendiente.'
