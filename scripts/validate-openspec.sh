#!/usr/bin/env bash
# Valida los artefactos de OpenSpec como lo hace la CI (ver README,
# "Integración continua"):
#   1. todas las specs vigentes, en modo estricto;
#   2. cada change en curso que ya tiene specs o declara skip_specs: true, en
#      modo estricto. Los que solo tienen la propuesta se omiten, para poder
#      subir propuestas a medio planificar.
# Corre todas las validaciones y termina con error si alguna falló.
set -uo pipefail

cd "$(dirname "$0")/.."

failed=0

echo "==> Specs vigentes"
openspec validate --specs --strict --no-interactive || failed=1

for dir in openspec/changes/*/; do
  change="$(basename "$dir")"
  [ "$change" = "archive" ] && continue

  if [ -n "$(find "$dir/specs" -name spec.md -print -quit 2>/dev/null)" ] ||
    grep -Eq '^skip_specs:[[:space:]]*true[[:space:]]*$' "$dir/.openspec.yaml" 2>/dev/null; then
    echo "==> Change $change"
    openspec validate "$change" --type change --strict --no-interactive || failed=1
  else
    echo "==> Change $change: solo propuesta, se omite"
  fi
done

if [ "$failed" -ne 0 ]; then
  echo "La validación de OpenSpec falló: revisa los errores de arriba." >&2
  exit 1
fi
echo "OpenSpec: todo válido."
