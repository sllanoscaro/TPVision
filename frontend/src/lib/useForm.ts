import { useCallback, useRef, useState } from "react";
import type { SummaryItem } from "../components/ErrorSummary";
import type { FieldErrors } from "./api";
import { FORM_ERRORS } from "./api";

const NO_ERRORS: FieldErrors = {};

// Si hay un botón del puntero presionado (un clic en curso).
let pointerPressed = false;
if (typeof document !== "undefined") {
  const release = () => (pointerPressed = false);
  document.addEventListener("pointerdown", () => (pointerPressed = true), true);
  document.addEventListener("pointerup", release, true);
  document.addEventListener("pointercancel", release, true);
}

/**
 * Ejecuta `apply` cuando termina el clic en curso: después de soltar el botón
 * del puntero (el `click` se despacha en esa misma tarea). Con el tacto, o al
 * salir con el teclado, el foco cambia después de soltar: basta la tarea siguiente.
 */
function afterClick(apply: () => void) {
  if (!pointerPressed) {
    setTimeout(apply, 0);
    return;
  }
  const onRelease = () => {
    document.removeEventListener("pointerup", onRelease, true);
    document.removeEventListener("pointercancel", onRelease, true);
    setTimeout(apply, 0);
  };
  document.addEventListener("pointerup", onRelease, true);
  document.addEventListener("pointercancel", onRelease, true);
}

export type Validator<V> = (values: V) => FieldErrors;

/**
 * Estado de un formulario con validación al salir de cada campo:
 * - al salir de un campo se muestra su error;
 * - al escribir solo se borra el error si ya quedó corregido;
 * - al enviar se validan todos y el foco va al resumen de errores.
 * Nada debe moverse mientras se hace clic: si el botón [Guardar] se desplaza
 * entre que se presiona y se suelta, el clic se pierde. Por eso el resumen
 * (`summaryErrors`) aparece solo tras un envío fallido, y el error de un campo
 * se muestra cuando termina el clic que lo hizo perder el foco.
 * Los errores del backend (400) se muestran en sus campos con `setServerErrors`.
 */
export function useForm<V extends Record<string, unknown>>(
  initial: V | (() => V),
  validate: Validator<V>,
) {
  const [values, setValues] = useState<V>(initial);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitFailed, setSubmitFailed] = useState(false);
  const summaryRef = useRef<HTMLDivElement>(null);
  const valuesRef = useRef(values);

  const setValue = useCallback(
    <K extends keyof V & string>(name: K, value: V[K]) => {
      const next = { ...valuesRef.current, [name]: value };
      valuesRef.current = next;
      setValues(next);
      // Al escribir solo se borra: el error del campo si quedó corregido y el general.
      setErrors((current) => {
        if (!current[name] && !current[FORM_ERRORS]) return current;
        const updated = { ...current };
        delete updated[FORM_ERRORS];
        if (current[name] && !validate(next)[name]) delete updated[name];
        return updated;
      });
    },
    [validate],
  );

  /** Reemplaza todos los valores (por ejemplo, al cargar los datos guardados). */
  const replaceValues = useCallback((next: V) => {
    valuesRef.current = next;
    setValues(next);
  }, []);

  // Campos cuyo error actual lo detectó el formulario (no el backend).
  const clientErrors = useRef(new Set<string>());

  /** Al salir de un campo. `related`: campos cuyo error depende de este (p. ej., la hora de término). */
  const blur = useCallback(
    (name: keyof V & string, related: string[] = []) =>
      afterClick(() => {
        const fieldErrors = validate(valuesRef.current);
        setErrors((current) => {
          const updated = { ...current };
          for (const key of [name, ...related]) {
            if (fieldErrors[key]) {
              updated[key] = fieldErrors[key];
              clientErrors.current.add(key);
            } else if (clientErrors.current.has(key)) {
              delete updated[key];
              clientErrors.current.delete(key);
            }
          }
          return updated;
        });
      }),
    [validate],
  );

  const focusSummary = useCallback(() => {
    requestAnimationFrame(() => summaryRef.current?.focus());
  }, []);

  /** Valida todo antes de enviar. Devuelve true si se puede enviar. */
  const check = useCallback((): boolean => {
    const fieldErrors = validate(valuesRef.current);
    setErrors(fieldErrors);
    clientErrors.current = new Set(Object.keys(fieldErrors));
    const failed = Object.keys(fieldErrors).length > 0;
    setSubmitFailed(failed);
    if (!failed) return true;
    focusSummary();
    return false;
  }, [validate, focusSummary]);

  const setServerErrors = useCallback(
    (fieldErrors: FieldErrors) => {
      setErrors(fieldErrors);
      setSubmitFailed(true);
      clientErrors.current.clear();
      focusSummary();
    },
    [focusSummary],
  );

  const error = (name: string): string | undefined => errors[name]?.[0];

  /** Errores para el resumen: vacío hasta el primer envío fallido. */
  const summaryErrors = submitFailed ? errors : NO_ERRORS;

  return {
    values,
    setValues: replaceValues,
    setValue,
    errors,
    summaryErrors,
    error,
    blur,
    check,
    setServerErrors,
    summaryRef,
  };
}

/**
 * Errores para el resumen, en el orden de los campos del formulario. Los
 * errores generales (FORM_ERRORS) van primero y sin enlace.
 */
export function summaryItems(
  errors: FieldErrors,
  order: string[],
  idFor: (name: string) => string,
): SummaryItem[] {
  const general = (errors[FORM_ERRORS] ?? []).map((message) => ({ message }));
  const known = order.filter((name) => errors[name]?.length);
  const others = Object.keys(errors).filter(
    (name) => name !== FORM_ERRORS && !order.includes(name),
  );
  return [
    ...general,
    ...[...known, ...others].map((name) => ({
      id: idFor(name),
      message: errors[name][0],
    })),
  ];
}
