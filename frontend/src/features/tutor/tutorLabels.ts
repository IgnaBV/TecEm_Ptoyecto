import { HINT_LEVEL_LABELS } from '../../types/missions.ts'
import type { TutorResponse } from '../../types/tutor.ts'

/**
 * Encabezado de una orientación de misión (contrato Fase 6.1 §7):
 * "Objetivo: «…» · Nivel n de 3 (Orientación|Comando|Sintaxis)". `null` si no hay nivel.
 */
export function guidanceHeaderText(response: TutorResponse): string | null {
  const level = response.assistance_level
  if (level === null) return null
  const position = `Nivel ${level} de 3 (${HINT_LEVEL_LABELS[level] ?? ''})`
  return response.objective_description ? `Objetivo: «${response.objective_description}» · ${position}` : position
}

/** Etiqueta de una pista del catálogo: "Pista {n} de 3 · {Orientación|Comando|Sintaxis}". */
export function hintLabelText(level: number): string {
  return `Pista ${level} de 3 · ${HINT_LEVEL_LABELS[level] ?? ''}`
}

/** Etiqueta visible de cada tipo de respuesta: deja claro qué es cada cosa. */
export function responseKindLabel(response: TutorResponse): string {
  switch (response.response_type) {
    case 'command_recommendation':
      return 'Recomendación'
    case 'generic_example':
      return 'Explicación general'
    case 'clarification':
      return 'Necesito un dato más'
    case 'error_explanation':
      return 'Explicación del error'
    case 'no_error':
      return 'Sin errores recientes'
    case 'unsupported_command':
      return 'No disponible en el laboratorio'
    case 'quick_help':
      return 'Ayuda rápida'
    case 'mission_guidance':
    case 'solution_guidance':
    case 'assistance_confirmation':
      return 'Ayuda sobre la misión'
    case 'abstention':
      if (response.status === 'model_unavailable') return 'Tutor sin modelo'
      if (response.status === 'out_of_scope') return 'Fuera del laboratorio'
      return 'No estoy seguro'
  }
}
