from app.db import connect
from app.services.confusion_service import ConfusionService
from app.services.peer_matching import PeerMatchError, PeerMatchingService


def _service(path, capacity=2):
    ConfusionService(path).initialize()
    return PeerMatchingService(path, mentoring_capacity=capacity)


def _make_sam_eligible_for_expected_value(path):
    """Set assessment-backed demo scores locally for tests needing a second mentor."""
    with connect(path) as connection:
        connection.execute(
            "UPDATE student_mastery SET score = 0.82 WHERE user_id = 'sam' AND concept_id = 'prob_basics'"
        )
        connection.execute(
            "UPDATE student_mastery SET score = 0.82 WHERE user_id = 'sam' AND concept_id = 'expected_value'"
        )


def test_returns_eligible_mentors_with_target_and_ancestors_ranked_deterministically(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    _make_sam_eligible_for_expected_value(path)
    result = service.match("alex", "expected_value")
    assert result["diagnosis"]["focus_concept_id"] == "pdf"
    assert result["required_concepts"] == ["prob_basics", "pdf"]
    assert [match["user_id"] for match in result["matches"]] == ["maya", "sam"]
    assert all("assessment-backed" in match["reason"].casefold() for match in result["matches"])
    assert all(set(match["mastery_by_concept"]) == set(result["required_concepts"]) for match in result["matches"])


def test_missing_prerequisite_mastery_excludes_candidate(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    _make_sam_eligible_for_expected_value(path)
    with connect(path) as connection:
        connection.execute("DELETE FROM student_mastery WHERE user_id = 'maya' AND concept_id = 'pdf'")
    matches = service.match("alex", "expected_value")["matches"]
    assert "maya" not in {match["user_id"] for match in matches}
    assert "sam" in {match["user_id"] for match in matches}


def test_self_reported_prerequisite_does_not_qualify(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    with connect(path) as connection:
        connection.execute(
            "UPDATE student_mastery SET evidence_source = 'self_reported' WHERE user_id = 'maya' AND concept_id = 'pdf'"
        )
    matches = service.match("alex", "expected_value")["matches"]
    assert "maya" not in {match["user_id"] for match in matches}


def test_insufficient_target_topic_mastery_excludes_candidate(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    _make_sam_eligible_for_expected_value(path)
    with connect(path) as connection:
        connection.execute(
            "UPDATE student_mastery SET score = 0.79 WHERE user_id = 'maya' AND concept_id = 'pdf'"
        )
    matches = service.match("alex", "expected_value")["matches"]
    assert "maya" not in {match["user_id"] for match in matches}
    assert "sam" in {match["user_id"] for match in matches}


def test_ranking_uses_active_load_after_mastery_and_is_repeatable(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    with connect(path) as connection:
        connection.execute(
            "UPDATE student_mastery SET score = 0.95 WHERE user_id = 'sam' AND concept_id = 'prob_basics'"
        )
        connection.execute(
            "UPDATE student_mastery SET score = 0.9 WHERE user_id = 'sam' AND concept_id IN ('pdf', 'expected_value')"
        )
        connection.execute(
            """INSERT INTO peer_help_interventions
               (learner_id, mentor_id, concept_id, focus_concept_id, status, created_at)
               VALUES ('alex', 'maya', 'pdf', 'pdf', 'active', '2026-01-01T00:00:00+00:00')"""
        )
    first = service.match("alex", "expected_value")
    second = service.match("alex", "expected_value")
    assert [match["user_id"] for match in first["matches"]] == ["sam", "maya"]
    assert first == second


def test_unavailable_or_opted_out_mentors_are_excluded(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    _make_sam_eligible_for_expected_value(path)
    with connect(path) as connection:
        connection.execute("UPDATE users SET is_available = 0 WHERE id = 'maya'")
        connection.execute("UPDATE users SET mentor_opt_in = 0 WHERE id = 'sam'")
    assert service.match("alex", "expected_value")["matches"] == []


def test_capacity_filters_full_mentors_and_assignment_enforces_limit(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path, capacity=1)
    _make_sam_eligible_for_expected_value(path)
    started = service.start_intervention("alex", "maya", "expected_value")
    assert started["status"] == "active"
    assert service.match("alex", "expected_value")["matches"][0]["user_id"] == "sam"
    try:
        service.start_intervention("alex", "maya", "expected_value")
    except PeerMatchError:
        pass
    else:
        raise AssertionError("a mentor at capacity must not receive another active intervention")


def test_multiple_prerequisite_levels_are_checked_including_target(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    with connect(path) as connection:
        connection.execute("UPDATE student_mastery SET score = 0.95 WHERE user_id = 'alex' AND concept_id = 'pdf'")
        connection.execute("UPDATE student_mastery SET score = 0.95 WHERE user_id = 'alex' AND concept_id = 'expected_value'")
        connection.execute("UPDATE student_mastery SET score = 0.95 WHERE user_id = 'sam' AND concept_id = 'variance'")
        connection.execute("UPDATE student_mastery SET score = 0.79 WHERE user_id = 'sam' AND concept_id = 'expected_value'")
    result = service.match("alex", "variance")
    assert result["required_concepts"] == ["prob_basics", "pdf", "expected_value", "variance"]
    assert [match["user_id"] for match in result["matches"]] == ["maya"]


def test_only_successful_completion_rewards_once_and_grants_badge_once(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    started = service.start_intervention("alex", "maya", "expected_value")
    with connect(path) as connection:
        before = {row["id"]: row["xp"] for row in connection.execute("SELECT id, xp FROM users")}
    completed = service.complete_intervention(started["intervention_id"], successful=True)
    assert completed["learner_xp_earned"] == 25
    assert completed["mentor_xp_earned"] == 40
    assert completed["mentor_badge_awarded"] is True
    duplicate = service.complete_intervention(started["intervention_id"], successful=True)
    assert duplicate["learner_xp_earned"] == duplicate["mentor_xp_earned"] == 0
    assert duplicate["mentor_badge_awarded"] is False
    with connect(path) as connection:
        after = {row["id"]: row["xp"] for row in connection.execute("SELECT id, xp FROM users")}
        badge_count = connection.execute("SELECT COUNT(*) FROM student_badges WHERE user_id = 'maya'").fetchone()[0]
    assert after["alex"] == before["alex"] + 25
    assert after["maya"] == before["maya"] + 40
    assert badge_count == 1


def test_unsuccessful_intervention_awards_nothing(tmp_path) -> None:
    path = tmp_path / "peer.sqlite3"
    service = _service(path)
    started = service.start_intervention("alex", "maya", "expected_value")
    completed = service.complete_intervention(started["intervention_id"], successful=False)
    assert completed["status"] == "unsuccessful"
    assert completed["learner_xp_earned"] == completed["mentor_xp_earned"] == 0
    assert completed["mentor_badge_awarded"] is False
