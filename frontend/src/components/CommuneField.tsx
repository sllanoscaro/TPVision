import { COMMUNES } from '../lib/customers'
import type { Commune } from '../lib/customers'
import { RadioField } from './RadioField'

/** Comuna obligatoria como grupo de opciones. */
export function CommuneField(props: {
  id: string
  name: string
  value: Commune | ''
  error?: string
  disabled?: boolean
  onChange: (commune: Commune) => void
}) {
  return <RadioField legend="Comuna" options={COMMUNES} {...props} />
}
