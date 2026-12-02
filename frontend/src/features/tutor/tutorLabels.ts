import type { TutorResponse } from '../../types/tutor.ts'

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
    case 'abstention':
      if (response.status === 'model_unavailable') return 'Tutor sin modelo'
      if (response.status === 'out_of_scope') return 'Fuera del laboratorio'
      return 'No estoy seguro'
  }
}
