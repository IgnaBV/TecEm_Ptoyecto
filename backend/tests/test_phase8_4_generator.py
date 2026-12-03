"""Generador automatico de retos (Fase 8.4, docs/CONTRACT_PHASE8_4.md §4).

Solubilidad comprobada con el simulador y el motor de evaluacion reales, a traves de la API
de vista previa del docente. Los helpers de las fases 8.1 a 8.3 se reutilizan tal cual.
"""

from __future__ import annotations

import itertools
import posixpath
from typing import Any

import pytest
from sqlalchemy import func, select

from app.models.classroom import Challenge
from app.services.classroom.generator import LENGTHS, THEMES, catalog, generate_challenge
from app.services.classroom.spec import (
    MAX_CONDITIONS,
    MAX_FS_DEPTH,
    MAX_FS_ENTRIES,
    MAX_HINTS,
    MAX_OBJECTIVES,
    SpecError,
    parse_spec,
)
from app.services.missions.catalog import HOME
from tests.missions_support import API, open_session
from tests.test_phase8x_classes_challenges import code, enroll, new_class, start, world

THEME_IDS = [theme.id for theme in THEMES]
LENGTH_IDS = list(LENGTHS)
DIFFICULTIES = [1, 2, 3, 4, 5]
SEEDS = [1, 2, 3, 4, 5]


def _cases(seeds: list[int] = SEEDS) -> list[tuple[str, str, int, int]]:
    return list(itertools.product(THEME_IDS, LENGTH_IDS, DIFFICULTIES, seeds))


def _solve_text(spec: dict[str, Any]) -> list[str]:
    """Textos que ve el estudiante (descripciones, instrucciones y pistas)."""
    texts = [spec["description"], spec["instructions"], *spec["hints"]]
    texts += [objective["description"] for objective in spec["objectives"]]
    return texts


def _post_draft(teacher: Any, class_id: str, spec: dict[str, Any]) -> dict[str, Any]:
    response = teacher.post(f"/classes/{class_id}/challenges", {"spec": spec})
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Validez y limites (sin API)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("theme", "length", "difficulty", "seed"), _cases())
def test_every_combination_is_a_valid_spec_within_the_limits(
    theme: str, length: str, difficulty: int, seed: int
) -> None:
    generated = generate_challenge(theme, difficulty, length, seed)
    spec = parse_spec(generated.spec)  # acepta el validador del constructor
    low, high = LENGTHS[length]

    assert low <= len(spec.objectives) <= high
    assert len(spec.objectives) <= MAX_OBJECTIVES
    assert len(spec.hints) <= MAX_HINTS
    assert len(spec.initial_fs) <= MAX_FS_ENTRIES
    assert all(entry.path.count("/") - HOME.count("/") <= MAX_FS_DEPTH for entry in spec.initial_fs)
    for objective in spec.objectives:
        assert len(objective.conditions) <= MAX_CONDITIONS
    assert 10 <= spec.base_points <= 1000
    assert generated.spec["assistance"] == {"tutor": "conceptual", "autonomy_bonus_pct": 10}

    # Escalado: dificultad baja = 1-2 condiciones y 4-5 pistas; alta = 3-6 y 1-2 pistas.
    *body, _final = spec.objectives  # el objetivo final (cwd_is) queda fuera de estas reglas
    if difficulty <= 2:
        assert 4 <= len(spec.hints) <= 5
        assert all(1 <= len(o.conditions) <= 2 for o in body)
    elif difficulty == 3:
        assert 1 <= len(spec.hints) <= 3
        assert all(1 <= len(o.conditions) <= 4 for o in body)
    else:
        # Los grupos grandes llegan a 6 condiciones; leer o listar sigue siendo una acción sola.
        assert 1 <= len(spec.hints) <= 2
        assert all(1 <= len(o.conditions) <= 6 for o in body)
        assert max(len(o.conditions) for o in body) >= 3


def test_the_generator_rejects_unknown_themes_lengths_and_difficulties() -> None:
    with pytest.raises(SpecError, match="Tema desconocido"):
        generate_challenge("cocina", 3, "medium", 1)
    with pytest.raises(SpecError, match="duración"):
        generate_challenge("oficina", 3, "eterno", 1)
    for bad in (0, 6, True, "3"):
        with pytest.raises(SpecError, match="dificultad"):
            generate_challenge("oficina", bad, "medium", 1)  # type: ignore[arg-type]
    with pytest.raises(SpecError, match="semilla"):
        generate_challenge("oficina", 3, "medium", -1)


# ---------------------------------------------------------------------------
# Determinismo, texto y estructura (sin API)
# ---------------------------------------------------------------------------
def test_the_same_seed_gives_the_same_challenge_and_other_seeds_differ() -> None:
    first = generate_challenge("servidor", 4, "long", 99)
    again = generate_challenge("servidor", 4, "long", 99)
    assert first == again
    variants = {
        (generate_challenge("oficina", 3, "medium", seed).spec["title"],
         generate_challenge("oficina", 3, "medium", seed).reference_solution)
        for seed in range(1, 6)
    }
    assert len(variants) > 1


def test_descriptions_and_hints_never_contain_a_reference_command_line() -> None:
    for theme, length, difficulty, seed in _cases():
        generated = generate_challenge(theme, difficulty, length, seed)
        for text in _solve_text(generated.spec):
            for line in generated.reference_solution:
                assert line not in text, f"{theme}/{length}/{difficulty}/{seed}: {line!r} aparece en {text!r}"


def test_cwd_is_appears_at_most_once_and_only_as_the_last_objective() -> None:
    for theme, length, difficulty, seed in _cases():
        objectives = generate_challenge(theme, difficulty, length, seed).spec["objectives"]
        kinds = [c["kind"] for o in objectives for c in o["conditions"]]
        assert kinds.count("cwd_is") <= 1
        for index, objective in enumerate(objectives[:-1]):
            assert all(c["kind"] != "cwd_is" for c in objective["conditions"]), index
        assert any(c["kind"] == "cwd_is" for c in objectives[-1]["conditions"])


def test_the_reference_solution_uses_only_commands_the_simulator_offers() -> None:
    allowed = {"pwd", "ls", "cd", "mkdir", "touch", "rm", "cp", "mv", "cat", "help", "clear"}
    for theme, length, difficulty, seed in _cases(seeds=[1, 2]):
        for line in generate_challenge(theme, difficulty, length, seed).reference_solution:
            tokens = line.split(" ")
            assert tokens[0] in allowed, line
            assert not any(token.startswith("-") for token in tokens[1:]), line  # sin opciones: no existen aquí


# ---------------------------------------------------------------------------
# Solubilidad real y no trivialidad (simulador y evaluacion reales)
# ---------------------------------------------------------------------------
def _start_preview(teacher: Any, class_id: str, challenge_id: str) -> dict[str, Any]:
    started = start(teacher, class_id, challenge_id, preview=True)
    assert started.status_code == 201, started.text
    return started.json()


@pytest.mark.parametrize(
    ("theme", "length", "difficulty", "seed"),
    [
        (theme, length, difficulty, seed)
        for theme, length, difficulty, seed in _cases(seeds=[11, 2024])
        if difficulty in (1, 3, 5)
    ],
)
def test_reference_solution_completes_every_objective_with_no_failed_command(
    theme: str, length: str, difficulty: int, seed: int
) -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        generated = generate_challenge(theme, difficulty, length, seed)
        challenge = _post_draft(teacher, klass["id"], generated.spec)

        attempt = _start_preview(teacher, klass["id"], challenge["id"])
        total = attempt["objectives_total"]
        assert total == len(generated.spec["objectives"])
        assert attempt["objectives_completed"] == 0  # no trivial: nada cumplido al empezar
        assert all(not o["completed"] for o in attempt["objectives"])

        last = None
        for line in generated.reference_solution:
            last = teacher.post(f"/challenge-attempts/{attempt['attempt_id']}/execute", {"command": line})
            assert last.status_code == 200, last.text
            assert last.json()["execution"]["success"] is True, (line, last.json()["execution"])
        assert last is not None
        assert last.json()["objectives_completed"] == total
        assert all(o["completed"] for o in last.json()["objectives"])

        validated = teacher.post(f"/challenge-attempts/{attempt['attempt_id']}/validate")
        assert validated.status_code == 200 and validated.json()["completed"] is True


def test_every_generated_case_starts_with_nothing_completed_in_the_real_engine() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        for theme, length, difficulty, seed in _cases(seeds=[3]):
            generated = generate_challenge(theme, difficulty, length, seed)
            challenge = _post_draft(teacher, klass["id"], generated.spec)
            attempt = _start_preview(teacher, klass["id"], challenge["id"])
            assert attempt["objectives_completed"] == 0, (theme, length, difficulty)


# ---------------------------------------------------------------------------
# API (contrato §2)
# ---------------------------------------------------------------------------
GENERATE_BODY: dict[str, Any] = {"theme": "oficina", "difficulty": 3, "length": "medium", "seed": 5}


def _count_challenges(class_id: str) -> int:
    with open_session() as db:
        return db.scalar(select(func.count()).select_from(Challenge).where(Challenge.class_id == class_id)) or 0


def test_owner_gets_the_generated_challenge_and_nothing_is_saved() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        before = _count_challenges(klass["id"])
        response = teacher.post(f"/classes/{klass['id']}/challenges/generate", GENERATE_BODY)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["seed"] == 5 and body["reference_solution"]
        expected = generate_challenge("oficina", 3, "medium", 5)
        assert body["spec"] == expected.spec
        assert body["reference_solution"] == list(expected.reference_solution)
        assert _count_challenges(klass["id"]) == before


def test_random_seed_is_returned_and_reproducible() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        body = {"theme": "servidor", "difficulty": 2, "length": "short", "seed": None}
        response = teacher.post(f"/classes/{klass['id']}/challenges/generate", body)
        assert response.status_code == 200, response.text
        seed = response.json()["seed"]
        assert isinstance(seed, int)
        expected = generate_challenge("servidor", 2, "short", seed)
        assert response.json()["spec"] == expected.spec


def test_students_and_other_teachers_get_the_same_error_as_on_create() -> None:
    with world() as make:
        owner, student, outsider = make("TEACHER"), make(), make("TEACHER")
        klass = new_class(owner)
        enroll(student, klass)
        create_error = outsider.post(f"/classes/{klass['id']}/challenges", {"spec": {"title": "x"}})
        for user in (student, outsider):
            response = user.post(f"/classes/{klass['id']}/challenges/generate", GENERATE_BODY)
            assert response.status_code == create_error.status_code == 404
            assert code(response) == code(create_error) == "class_not_found"


def test_generation_requires_the_csrf_token() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        response = teacher.client.post(f"{API}/classes/{klass['id']}/challenges/generate", json=GENERATE_BODY)
        assert response.status_code == 403


def test_invalid_theme_or_difficulty_is_a_readable_422() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        bad_theme = teacher.post(
            f"/classes/{klass['id']}/challenges/generate", {**GENERATE_BODY, "theme": "cocina"}
        )
        assert bad_theme.status_code == 422 and code(bad_theme) == "invalid_challenge"
        bad_difficulty = teacher.post(
            f"/classes/{klass['id']}/challenges/generate", {**GENERATE_BODY, "difficulty": 9}
        )
        assert bad_difficulty.status_code == 422 and code(bad_difficulty) == "invalid_challenge"


def test_builder_meta_lists_the_generator_themes_and_lengths() -> None:
    with world() as make:
        teacher = make("TEACHER")
        meta = teacher.get("/classes/meta").json()
        assert len(meta["generator_themes"]) >= 4
        assert {t["id"] for t in meta["generator_themes"]} == set(THEME_IDS)
        assert all(set(t) == {"id", "label", "description"} for t in meta["generator_themes"])
        lengths = {item["id"]: item for item in meta["generator_lengths"]}
        assert lengths["short"]["objectives"] == "4–5" and lengths["medium"]["objectives"] == "7–9"
        assert lengths["long"]["objectives"] == "11–14"


def test_generated_long_challenge_is_saved_published_and_scored_for_a_student() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        generated = teacher.post(
            f"/classes/{klass['id']}/challenges/generate",
            {"theme": "respaldo", "difficulty": 4, "length": "long", "seed": 77},
        ).json()
        challenge = _post_draft(teacher, klass["id"], generated["spec"])
        published = teacher.post(f"/classes/{klass['id']}/challenges/{challenge['id']}/publish")
        assert published.status_code == 200, published.text

        attempt = start(student, klass["id"], challenge["id"])
        assert attempt.status_code == 201, attempt.text
        attempt_id = attempt.json()["attempt_id"]
        for line in generated["reference_solution"]:
            result = student.post(f"/challenge-attempts/{attempt_id}/execute", {"command": line})
            assert result.status_code == 200 and result.json()["execution"]["success"] is True, line

        validated = student.post(f"/challenge-attempts/{attempt_id}/validate").json()
        assert validated["completed"] is True
        assert validated["award"]["base_points"] == generated["spec"]["base_points"]
        assert validated["award"]["total"] >= generated["spec"]["base_points"]


# ---------------------------------------------------------------------------
# Coherencia pedagógica: categorías, temporales, notas, anidamiento y orden narrativo
# ---------------------------------------------------------------------------
def _moves(line: str) -> bool:
    return line.split(" ", 1)[0] in ("mv", "cp")


def _phase(conditions: list[dict[str, Any]], inbox: str) -> int:
    """Fase narrativa de un objetivo: 0 leer, 1 revisar bandeja, 2 estructura, 3 clasificar,
    4 copia de seguridad, 5 limpieza, 6 comprobar, 7 terminar en carpeta."""
    kinds = [c["kind"] for c in conditions]
    if "cwd_is" in kinds:
        return 7
    if "file_content_equals" in kinds:
        return 4
    for condition in conditions:
        if condition["kind"] == "command_succeeded" and condition["command"] == "cat":
            return 0
        if condition["kind"] == "command_succeeded" and condition["command"] == "ls":
            return 1 if condition["target"] == posixpath.join(HOME, inbox) else 6
    if all(kind == "path_absent" for kind in kinds):
        return 5
    if any(c["kind"] == "path_exists" and c.get("node_type") == "directory" for c in conditions):
        return 2
    return 3


def _all_cases_with_catalog() -> list[tuple[str, str, int, int]]:
    return _cases(seeds=[1, 2, 3])


def test_every_moved_file_ends_in_the_folder_of_its_category() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        cat = catalog(theme)
        for line in generate_challenge(theme, difficulty, length, seed).reference_solution:
            if not _moves(line):
                continue
            tokens = line.split(" ")
            if line.startswith("mv "):
                source, dest = tokens[1], tokens[2]
                # Solo se clasifica desde la bandeja: no hay segundos movimientos dentro de las carpetas.
                assert posixpath.dirname(source) == cat["inbox"], line
                name = posixpath.basename(source)
                assert name in cat["file_category"], line
                assert posixpath.dirname(dest) == cat["file_category"][name], line


def test_temporary_files_are_only_deleted_never_moved_or_copied() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        cat = catalog(theme)
        generated = generate_challenge(theme, difficulty, length, seed)
        for line in generated.reference_solution:
            tokens = line.split(" ")
            for temp in cat["temps"]:
                if any(posixpath.basename(token) == temp for token in tokens[1:]):
                    assert tokens[0] == "rm", f"{theme}/{length}/{difficulty}/{seed}: {line}"
        for objective in generated.spec["objectives"]:
            for condition in objective["conditions"]:
                if any(posixpath.basename(condition.get("path", "")) == temp for temp in cat["temps"]):
                    assert condition["kind"] == "path_absent", condition


def test_instruction_notes_are_only_read_never_moved_or_copied() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        cat = catalog(theme)
        generated = generate_challenge(theme, difficulty, length, seed)
        for line in generated.reference_solution:
            tokens = line.split(" ")
            if any(posixpath.basename(token) == cat["note"] for token in tokens[1:]):
                assert tokens[0] == "cat", line
        for objective in generated.spec["objectives"]:
            for condition in objective["conditions"]:
                if posixpath.basename(condition.get("target", "")) == cat["note"]:
                    assert condition["command"] == "cat", condition
                assert posixpath.basename(condition.get("path", "")) != cat["note"], condition


def test_distractor_files_are_never_touched() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        cat = catalog(theme)
        generated = generate_challenge(theme, difficulty, length, seed)
        for line in generated.reference_solution:
            assert not any(posixpath.basename(token) in cat["distractors"] for token in line.split(" ")[1:]), line


def test_no_generated_path_contains_a_copy_of_a_copy() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        generated = generate_challenge(theme, difficulty, length, seed)
        text = repr(generated.spec) + " ".join(generated.reference_solution)
        assert "_copia_copia" not in text and "_copia" not in text


def test_generated_directories_are_at_most_four_levels_below_home() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        generated = generate_challenge(theme, difficulty, length, seed)
        paths = [e["path"] for e in generated.spec["initial_fs"] if e["type"] == "directory"]
        paths += [
            posixpath.join(HOME, line.split(" ", 1)[1])
            for line in generated.reference_solution
            if line.startswith("mkdir ")
        ]
        for path in paths:
            depth = len(posixpath.relpath(path, HOME).split("/"))
            assert depth <= 4, f"{theme}/{length}/{difficulty}/{seed}: {path}"


def test_objectives_follow_the_narrative_order_and_group_one_kind_each() -> None:
    for theme, length, difficulty, seed in _all_cases_with_catalog():
        cat = catalog(theme)
        inbox = posixpath.join(HOME, cat["inbox"])
        generated = generate_challenge(theme, difficulty, length, seed)
        phases = []
        for objective in generated.spec["objectives"]:
            objective_phases = {_phase(objective["conditions"], cat["inbox"])}
            assert len(objective_phases) == 1, objective["description"]  # un tipo de acción por objetivo
            phases.append(objective_phases.pop())
        assert phases == sorted(phases), f"{theme}/{length}/{difficulty}/{seed}: {phases}"
        assert phases[0] == 0 and phases[-1] == 7  # empieza leyendo la nota y termina en una carpeta
        assert any(e["path"] == inbox and e["type"] == "directory" for e in generated.spec["initial_fs"])
