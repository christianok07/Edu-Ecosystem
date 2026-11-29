import pytest

from app.services.graph_service import ConceptGraph, build_concept_graph


@pytest.fixture
def graph() -> ConceptGraph:
    return build_concept_graph()


def test_returns_direct_prerequisites(graph: ConceptGraph) -> None:
    assert graph.direct_prerequisites("expected_value") == ["pdf", "prob_basics"]
    assert graph.direct_prerequisites("prob_basics") == []


def test_returns_all_ancestors_across_branches_in_topological_order(graph: ConceptGraph) -> None:
    assert graph.prerequisite_ancestors("variance") == ["prob_basics", "pdf", "expected_value"]


def test_returns_all_descendants_without_duplicates(graph: ConceptGraph) -> None:
    assert graph.descendants("pdf") == ["cdf", "expected_value", "variance"]


def test_unlockable_requires_all_direct_prerequisites(graph: ConceptGraph) -> None:
    assert graph.is_unlockable("prob_basics", {})
    assert not graph.is_unlockable("expected_value", {"prob_basics": 0.9})
    assert graph.is_unlockable("expected_value", {"prob_basics": 0.9, "pdf": 0.8})
    assert not graph.is_unlockable("expected_value", {
        "prob_basics": 0.9,
        "pdf": 0.8,
        "expected_value": 0.95,
    })


def test_skill_tree_has_frontend_fields_and_derived_states(graph: ConceptGraph) -> None:
    payload = graph.skill_tree({"prob_basics": 0.8, "pdf": 0.7})
    nodes = {node["id"]: node for node in payload["nodes"]}
    assert payload["threshold"] == 0.8
    assert nodes["prob_basics"]["state"] == "mastered"
    assert nodes["pdf"]["state"] == "in_progress"
    assert nodes["cdf"]["state"] == "locked"
    assert {"source": "pdf", "target": "expected_value"} in payload["edges"]
    assert all("tree_x" in node and "tree_y" in node and "xp_reward" in node for node in nodes.values())


def test_in_progress_requires_assessment_mastery_and_mastered_direct_prerequisites(graph: ConceptGraph) -> None:
    tree = graph.skill_tree({"prob_basics": 0.9, "pdf": 0.35, "cdf": 0.2})
    nodes = {node["id"]: node for node in tree["nodes"]}
    assert nodes["pdf"]["state"] == "in_progress"
    assert nodes["cdf"]["state"] == "locked"

    after_unlock = graph.skill_tree({"prob_basics": 0.9, "pdf": 0.8, "cdf": 0.2})
    nodes_after_unlock = {node["id"]: node for node in after_unlock["nodes"]}
    assert nodes_after_unlock["cdf"]["state"] == "in_progress"


def test_rejects_cycles() -> None:
    concepts = [{"id": "a"}, {"id": "b"}]
    with pytest.raises(ValueError, match="directed acyclic graph"):
        ConceptGraph(concepts, [("a", "b"), ("b", "a")])


def test_unknown_concept_raises_key_error(graph: ConceptGraph) -> None:
    with pytest.raises(KeyError, match="Unknown concept"):
        graph.descendants("not-a-concept")
