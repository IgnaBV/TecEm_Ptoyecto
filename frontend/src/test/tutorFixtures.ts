import type { TutorResponse, TutorSuggestionsResponse } from '../types/tutor.ts'

/** Respuesta de recomendación válida y insertable (por defecto). */
export function tutorResponse(overrides: Partial<TutorResponse> = {}): TutorResponse {
  return {
    status: 'answered',
    response_type: 'command_recommendation',
    source: 'model',
    intent: 'crear_directorio',
    title: 'Crear un directorio',
    message: 'Puedes crear la carpeta con `mkdir`.',
    explanation: null,
    command: 'mkdir proyectos',
    syntax: 'mkdir DIRECTORIO...',
    example: 'mkdir proyectos',
    notes: [],
    warnings: [],
    missing_parameters: [],
    candidates: [],
    can_insert: true,
    context_used: true,
    diagnosis: null,
    assistance: null,
    autonomy_affected: false,
    objective_key: null,
    objective_description: null,
    assistance_level: null,
    assistance_offer: false,
    ...overrides,
  }
}

/** Sugerencias iniciales del tutor (sin error reciente). */
export function tutorSuggestions(overrides: Partial<TutorSuggestionsResponse> = {}): TutorSuggestionsResponse {
  return {
    model_available: true,
    model_version: '2.0.0',
    current_directory: '/home/estudiante',
    last_error: null,
    suggestions: [
      { id: 'commands', label: '¿Qué comandos puedo usar?', action: 'topic', topic: 'commands' },
      { id: 'navigation', label: '¿Cómo me muevo entre carpetas?', action: 'topic', topic: 'navigation' },
      { id: 'create', label: '¿Cómo creo un archivo o una carpeta?', action: 'topic', topic: 'create' },
    ],
    ...overrides,
  }
}
