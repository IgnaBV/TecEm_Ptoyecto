import type {
  ChallengeAttempt,
  ChallengeCard,
  ClassAnalytics,
  ClassDetail,
  ClassList,
  ClassRanking,
  MyTeacherStatus,
} from '../types/classroom.ts'

export function challengeCard(overrides: Partial<ChallengeCard> = {}): ChallengeCard {
  return {
    id: 'ch-1',
    title: 'Organiza la empresa',
    description: 'Ordena los documentos.',
    difficulty: 4,
    base_points: 500,
    status: 'published',
    version: 1,
    published_version: 1,
    availability: 'open',
    opens_at: null,
    due_at: null,
    max_attempts: null,
    time_limit_minutes: null,
    objectives: 4,
    commands: ['mkdir', 'mv'],
    tutor: 'conceptual',
    my_state: 'not_started',
    attempts_used: 0,
    my_points: 0,
    active_attempt_id: null,
    has_unpublished_changes: null,
    ...overrides,
  }
}

export function classDetail(overrides: Partial<ClassDetail> = {}): ClassDetail {
  return {
    id: 'cls-1',
    name: 'Linux 101',
    description: 'Curso de prueba',
    role: 'student',
    teacher_name: 'Profe Ruiz',
    status: 'active',
    members: 2,
    invite_code: null,
    invite_enabled: null,
    adaptive_enabled: false,
    my_points: 600,
    my_position: 1,
    challenges: [challengeCard()],
    ...overrides,
  }
}

export function classRanking(): ClassRanking {
  return {
    total: 2,
    items: [
      { position: 1, username: 'ana.lopez', display_name: 'Ana López', points: 600, challenges_completed: 1, is_me: true },
      { position: 2, username: 'beto', display_name: 'Beto Ruiz', points: 0, challenges_completed: 0, is_me: false },
    ],
  }
}

export function classList(overrides: Partial<ClassList> = {}): ClassList {
  return {
    is_teacher: false,
    items: [
      {
        id: 'cls-1',
        name: 'Linux 101',
        description: 'Curso de prueba',
        role: 'student',
        teacher_name: 'Profe Ruiz',
        members: 2,
        challenges: 1,
        status: 'active',
        invite_code: null,
      },
    ],
    ...overrides,
  }
}

export function teacherStatus(overrides: Partial<MyTeacherStatus> = {}): MyTeacherStatus {
  return { role: 'STUDENT', is_teacher: false, request: null, ...overrides }
}

export function classAnalytics(): ClassAnalytics {
  return {
    members: 2,
    active_students: 2,
    challenges_published: 1,
    completion_rate: 0.5,
    success_rate: 0.75,
    avg_attempts_per_challenge: 1.5,
    avg_time_seconds: 300,
    hints_used: 1,
    tutor_requests: 2,
    top_failed_commands: [{ label: 'rm', value: 3 }],
    score_distribution: [
      { label: '0', value: 1 },
      { label: '1-250', value: 0 },
      { label: '501+', value: 1 },
    ],
    points_timeline: [],
    challenges: [
      {
        challenge_id: 'ch-1',
        title: 'Organiza la empresa',
        status: 'published',
        attempts: 2,
        completions: 1,
        students_completed: 1,
        avg_attempts_to_complete: 1,
        avg_time_seconds: 300,
        hardest_objectives: [{ key: 'o02', description: 'Mueve el informe', pending_in: 1 }],
      },
    ],
    students: [
      {
        username: 'ana.lopez',
        display_name: 'Ana López',
        points: 600,
        position: 1,
        challenges_completed: 1,
        attempts: 1,
        commands_total: 6,
        success_rate: 1,
        hints_used: 0,
        tutor_requests: 0,
        last_activity_at: '2026-12-01T10:00:00Z',
        needs_support: false,
      },
      {
        username: 'beto',
        display_name: 'Beto Ruiz',
        points: 0,
        position: 2,
        challenges_completed: 0,
        attempts: 1,
        commands_total: 8,
        success_rate: 0.25,
        hints_used: 1,
        tutor_requests: 2,
        last_activity_at: null,
        needs_support: true,
      },
    ],
  }
}

export function challengeAttempt(overrides: Partial<ChallengeAttempt> = {}): ChallengeAttempt {
  return {
    attempt_id: 'att-1',
    class_id: 'cls-1',
    challenge_id: 'ch-1',
    version: 1,
    title: 'Organiza la empresa',
    instructions: 'Crea la carpeta archivo.',
    description: '',
    status: 'active',
    is_preview: false,
    attempt_number: 1,
    lab_session_id: 'env-1',
    started_at: '2026-12-01T10:00:00Z',
    expires_at: null,
    objectives: [
      { key: 'o01', description: 'Crea la carpeta empresa/archivo', completed: true },
      { key: 'o02', description: 'Mueve el informe', completed: false },
    ],
    objectives_completed: 1,
    objectives_total: 2,
    hints: [],
    hints_total: 2,
    tutor: 'conceptual',
    autonomy_bonus_pct: 20,
    commands: ['mkdir', 'mv'],
    commands_total: 1,
    commands_success: 1,
    commands_failed: 0,
    points_awarded: 0,
    ...overrides,
  }
}
