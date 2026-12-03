"""Endpoints de docentes, clases y retos personalizados (Fases 8.1 a 8.3, docs/CONTRACT_PHASE8_X.md §9).

Sin logica de negocio: autorizan y delegan en app/services/classroom. Todas las rutas
exigen sesion; las que modifican datos exigen ademas el token CSRF.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps_auth import CsrfAuth, CurrentAuth
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.models.user import User
from app.schemas.classroom import (
    BuilderMetaOut,
    ChallengeAttemptOut,
    ChallengeDetailOut,
    ChallengeExecuteIn,
    ChallengeExecuteOut,
    ChallengeValidateOut,
    ChallengeWriteIn,
    ClassAnalyticsOut,
    ClassCreateIn,
    ClassDetailOut,
    ClassListOut,
    ClassRankingOut,
    ClassSummaryOut,
    ClassUpdateIn,
    GenerateChallengeIn,
    GeneratedChallengeOut,
    GeneratorLengthOut,
    GeneratorThemeOut,
    JoinClassIn,
    MyTeacherStatusOut,
    StartChallengeIn,
    TeacherRequestIn,
    TeacherRequestListOut,
    TeacherRequestOut,
)
from app.services.ai.registry import AIModelRegistry, get_ai_registry
from app.services.classroom import attempts, challenges, classes, generator, presenter
from app.services.classroom.challenges import Schedule
from app.services.classroom.errors import ClassroomError
from app.services.classroom.spec import (
    CONDITION_KINDS,
    MAX_CONDITIONS,
    MAX_FILE_CONTENT,
    MAX_FS_ENTRIES,
    MAX_HINTS,
    MAX_OBJECTIVES,
    MAX_POINTS,
    MIN_POINTS,
    TUTOR_MODES,
)
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.missions.catalog import HOME

router = APIRouter(tags=["classroom"])

DbDep = Annotated[Session, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
RegistryDep = Annotated[AIModelRegistry, Depends(get_ai_registry)]


def _http(exc: ClassroomError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message, **exc.extra})


def _schedule(payload: ChallengeWriteIn) -> Schedule:
    s = payload.schedule
    return Schedule(s.opens_at, s.due_at, s.max_attempts, s.time_limit_minutes)


# ---------------------------------------------------------------------------
# Cuentas docentes
# ---------------------------------------------------------------------------
def _my_status(db: Session, user: User) -> MyTeacherStatusOut:
    request = classes.my_teacher_request(db, user.id)
    return MyTeacherStatusOut(
        role=user.role,
        is_teacher=classes.is_teacher(user),
        request=presenter.teacher_request_out(request) if request else None,
    )


@router.get("/teachers/me", response_model=MyTeacherStatusOut, summary="Rol actual y solicitud docente")
def teacher_status(auth: CurrentAuth, db: DbDep) -> MyTeacherStatusOut:
    return _my_status(db, auth.user)


@router.post(
    "/teachers/request",
    response_model=MyTeacherStatusOut,
    status_code=status.HTTP_201_CREATED,
    summary="Solicita una cuenta docente (la autoriza un administrador)",
)
def request_teacher(payload: TeacherRequestIn, auth: CsrfAuth, db: DbDep) -> MyTeacherStatusOut:
    try:
        classes.request_teacher(db, auth.user, payload.message.strip())
    except ClassroomError as exc:
        raise _http(exc) from exc
    return _my_status(db, auth.user)


@router.get("/admin/teacher-requests", response_model=TeacherRequestListOut, summary="Solicitudes docentes (admin)")
def list_requests(auth: CurrentAuth, db: DbDep) -> TeacherRequestListOut:
    try:
        rows = classes.list_teacher_requests(db, auth.user)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return TeacherRequestListOut(items=[presenter.teacher_request_out(r, u) for r, u in rows])


@router.post(
    "/admin/teacher-requests/{request_id}/{decision}",
    response_model=TeacherRequestOut,
    summary="Aprueba o rechaza una solicitud docente (admin)",
)
def decide_request(request_id: int, decision: str, auth: CsrfAuth, db: DbDep) -> TeacherRequestOut:
    if decision not in ("approve", "reject"):
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Acción desconocida."})
    try:
        request = classes.decide_teacher_request(db, auth.user, request_id, decision == "approve")
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.teacher_request_out(request, db.get(User, request.user_id))


# ---------------------------------------------------------------------------
# Clases
# ---------------------------------------------------------------------------
@router.get("/classes/meta", response_model=BuilderMetaOut, summary="Opciones del constructor de retos")
def builder_meta(auth: CurrentAuth) -> BuilderMetaOut:
    return BuilderMetaOut(
        condition_kinds=list(CONDITION_KINDS),
        commands=sorted(name for name in COMMAND_REGISTRY if name not in ("help", "clear")),
        tutor_modes=list(TUTOR_MODES),
        limits={
            "fs_entries": MAX_FS_ENTRIES,
            "objectives": MAX_OBJECTIVES,
            "conditions": MAX_CONDITIONS,
            "hints": MAX_HINTS,
            "file_content": MAX_FILE_CONTENT,
            "min_points": MIN_POINTS,
            "max_points": MAX_POINTS,
        },
        home=HOME,
        generator_themes=[GeneratorThemeOut(id=t.id, label=t.label, description=t.description) for t in generator.THEMES],
        generator_lengths=[
            GeneratorLengthOut(id=item.id, label=item.label, objectives=item.objectives)
            for item in generator.LENGTH_OPTIONS
        ],
    )


@router.get("/classes", response_model=ClassListOut, summary="Clases que impartes y en las que estás inscrito")
def list_classes(auth: CurrentAuth, db: DbDep) -> ClassListOut:
    items = classes.list_classes(db, auth.user)
    return ClassListOut(
        is_teacher=classes.is_teacher(auth.user),
        items=[
            ClassSummaryOut(
                id=item.classroom.id,
                name=item.classroom.name,
                description=item.classroom.description,
                role=item.role,
                teacher_name=item.teacher_name,
                members=item.members,
                challenges=item.challenges,
                status=item.classroom.status,
                invite_code=item.classroom.invite_code if item.role == "teacher" else None,
            )
            for item in items
        ],
    )


@router.post("/classes", response_model=ClassDetailOut, status_code=status.HTTP_201_CREATED, summary="Crea una clase")
def create_class(payload: ClassCreateIn, auth: CsrfAuth, db: DbDep) -> ClassDetailOut:
    try:
        classroom = classes.create_class(db, auth.user, payload.name, payload.description)
        return presenter.class_detail(db, auth.user, classes.access(db, auth.user, classroom.id))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.post("/classes/join", response_model=ClassDetailOut, summary="Únete a una clase con su código")
def join_class(payload: JoinClassIn, auth: CsrfAuth, db: DbDep) -> ClassDetailOut:
    try:
        classroom = classes.join(db, auth.user, payload.code)
        return presenter.class_detail(db, auth.user, classes.access(db, auth.user, classroom.id))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.get("/classes/{class_id}", response_model=ClassDetailOut, summary="Detalle de una clase")
def class_detail(class_id: str, auth: CurrentAuth, db: DbDep) -> ClassDetailOut:
    try:
        return presenter.class_detail(db, auth.user, classes.access(db, auth.user, class_id))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.patch("/classes/{class_id}", response_model=ClassDetailOut, summary="Configura la clase (docente)")
def update_class(class_id: str, payload: ClassUpdateIn, auth: CsrfAuth, db: DbDep) -> ClassDetailOut:
    try:
        classes.update_class(db, auth.user, class_id, **payload.model_dump(exclude_none=True))
        return presenter.class_detail(db, auth.user, classes.access(db, auth.user, class_id))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.post("/classes/{class_id}/invite-code", response_model=ClassDetailOut, summary="Genera un código nuevo")
def regenerate_code(class_id: str, auth: CsrfAuth, db: DbDep) -> ClassDetailOut:
    try:
        classes.regenerate_code(db, auth.user, class_id)
        return presenter.class_detail(db, auth.user, classes.access(db, auth.user, class_id))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.post("/classes/{class_id}/leave", status_code=status.HTTP_204_NO_CONTENT, summary="Sal de una clase")
def leave_class(class_id: str, auth: CsrfAuth, db: DbDep) -> Response:
    try:
        classes.leave(db, auth.user, class_id)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/classes/{class_id}/members/{username}/remove",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Quita a un estudiante de la clase (docente)",
)
def remove_member(class_id: str, username: str, auth: CsrfAuth, db: DbDep) -> Response:
    try:
        classes.remove_member(db, auth.user, class_id, username)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/classes/{class_id}/ranking", response_model=ClassRankingOut, summary="Ranking propio de la clase")
def class_ranking(class_id: str, auth: CurrentAuth, db: DbDep) -> ClassRankingOut:
    try:
        classes.access(db, auth.user, class_id)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.ranking(db, class_id, auth.user.id)


@router.get("/classes/{class_id}/analytics", response_model=ClassAnalyticsOut, summary="Analítica de la clase (docente)")
def class_analytics(class_id: str, auth: CurrentAuth, db: DbDep) -> ClassAnalyticsOut:
    try:
        classes.teacher_access(db, auth.user, class_id)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.analytics(db, class_id)


# ---------------------------------------------------------------------------
# Retos
# ---------------------------------------------------------------------------
@router.post(
    "/classes/{class_id}/challenges",
    response_model=ChallengeDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crea un reto en borrador (docente)",
)
def create_challenge(class_id: str, payload: ChallengeWriteIn, auth: CsrfAuth, db: DbDep) -> ChallengeDetailOut:
    try:
        challenge = challenges.create(db, auth.user, class_id, payload.spec, _schedule(payload))
        version = challenges.get_version(db, challenge.id, challenge.latest_version)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.challenge_detail(db, challenge, version, "teacher")


@router.post(
    "/classes/{class_id}/challenges/generate",
    response_model=GeneratedChallengeOut,
    summary="Genera un reto automáticamente (docente). No guarda nada",
)
def generate_challenge_route(
    class_id: str, payload: GenerateChallengeIn, auth: CsrfAuth, db: DbDep
) -> GeneratedChallengeOut:
    try:
        generated = challenges.generate(
            db, auth.user, class_id, payload.theme, payload.difficulty, payload.length, payload.seed
        )
    except ClassroomError as exc:
        raise _http(exc) from exc
    return GeneratedChallengeOut(
        spec=generated.spec, reference_solution=list(generated.reference_solution), seed=generated.seed
    )


@router.get("/classes/{class_id}/challenges/{challenge_id}", response_model=ChallengeDetailOut, summary="Detalle del reto")
def challenge_detail(class_id: str, challenge_id: str, auth: CurrentAuth, db: DbDep) -> ChallengeDetailOut:
    try:
        found = classes.access(db, auth.user, class_id)
        if found.role == "teacher":
            challenge = challenges.teacher_challenge(db, auth.user, class_id, challenge_id)
            version = challenges.get_version(db, challenge.id, challenge.latest_version)
        else:
            challenge, version = challenges.student_version(db, auth.user, class_id, challenge_id)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.challenge_detail(db, challenge, version, found.role)


@router.patch(
    "/classes/{class_id}/challenges/{challenge_id}",
    response_model=ChallengeDetailOut,
    summary="Guarda cambios (si ya estaba publicado, crea una versión nueva)",
)
def update_challenge(
    class_id: str, challenge_id: str, payload: ChallengeWriteIn, auth: CsrfAuth, db: DbDep
) -> ChallengeDetailOut:
    try:
        challenge = challenges.update(db, auth.user, class_id, challenge_id, payload.spec, _schedule(payload))
        version = challenges.get_version(db, challenge.id, challenge.latest_version)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.challenge_detail(db, challenge, version, "teacher")


@router.post(
    "/classes/{class_id}/challenges/{challenge_id}/start",
    response_model=ChallengeAttemptOut,
    summary="Inicia o reanuda un intento (el docente lo prueba en vista previa)",
)
def start_challenge(
    class_id: str,
    challenge_id: str,
    payload: StartChallengeIn,
    auth: CsrfAuth,
    db: DbDep,
    settings: SettingsDep,
    response: Response,
) -> ChallengeAttemptOut:
    try:
        view, created = attempts.start(db, auth.user, class_id, challenge_id, settings, preview=payload.preview)
    except ClassroomError as exc:
        raise _http(exc) from exc
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return presenter.attempt_out(view)


@router.post(
    "/classes/{class_id}/challenges/{challenge_id}/{action}",
    response_model=ChallengeDetailOut,
    summary="Publica o archiva el reto (docente)",
)
def challenge_action(class_id: str, challenge_id: str, action: str, auth: CsrfAuth, db: DbDep) -> ChallengeDetailOut:
    handlers = {"publish": challenges.publish, "archive": challenges.archive}
    handler = handlers.get(action)
    if handler is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Acción desconocida."})
    try:
        challenge = handler(db, auth.user, class_id, challenge_id)
        version = challenges.get_version(db, challenge.id, challenge.latest_version)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return presenter.challenge_detail(db, challenge, version, "teacher")


# ---------------------------------------------------------------------------
# Intentos
# ---------------------------------------------------------------------------
@router.get("/challenge-attempts/{attempt_id}", response_model=ChallengeAttemptOut, summary="Estado de un intento")
def get_attempt(attempt_id: str, auth: CurrentAuth, db: DbDep, settings: SettingsDep) -> ChallengeAttemptOut:
    try:
        return presenter.attempt_out(attempts.view(db, auth.user, attempt_id, settings))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.post(
    "/challenge-attempts/{attempt_id}/execute",
    response_model=ChallengeExecuteOut,
    summary="Ejecuta una orden en el entorno del reto",
)
def execute(
    attempt_id: str, payload: ChallengeExecuteIn, auth: CsrfAuth, db: DbDep, settings: SettingsDep
) -> ChallengeExecuteOut:
    try:
        result = attempts.execute(db, auth.user, attempt_id, payload.command, settings)
    except ClassroomError as exc:
        raise _http(exc) from exc
    objectives = presenter._objectives(result.objectives)
    return ChallengeExecuteOut(
        execution=result.execution,
        objectives=objectives,
        objectives_completed=sum(1 for o in objectives if o.completed),
        objectives_total=len(objectives),
    )


@router.post("/challenge-attempts/{attempt_id}/hint", response_model=ChallengeAttemptOut, summary="Revela la siguiente pista")
def hint(attempt_id: str, auth: CsrfAuth, db: DbDep, settings: SettingsDep) -> ChallengeAttemptOut:
    try:
        return presenter.attempt_out(attempts.hint(db, auth.user, attempt_id, settings))
    except ClassroomError as exc:
        raise _http(exc) from exc


@router.post(
    "/challenge-attempts/{attempt_id}/validate",
    response_model=ChallengeValidateOut,
    summary="Comprueba los objetivos y completa el reto si se cumplen",
)
def validate(
    attempt_id: str, auth: CsrfAuth, db: DbDep, settings: SettingsDep, registry: RegistryDep
) -> ChallengeValidateOut:
    predictor = registry.adaptive.predictor if registry.adaptive.available else None
    try:
        result = attempts.validate(db, auth.user, attempt_id, settings, predictor=predictor)
    except ClassroomError as exc:
        raise _http(exc) from exc
    return ChallengeValidateOut(
        completed=result.completed,
        attempt=presenter.attempt_out(result.view),
        award=presenter.award_out(result.award),
    )


@router.post("/challenge-attempts/{attempt_id}/abandon", response_model=ChallengeAttemptOut, summary="Abandona el intento")
def abandon(attempt_id: str, auth: CsrfAuth, db: DbDep, settings: SettingsDep) -> ChallengeAttemptOut:
    try:
        return presenter.attempt_out(attempts.abandon(db, auth.user, attempt_id, settings))
    except ClassroomError as exc:
        raise _http(exc) from exc
