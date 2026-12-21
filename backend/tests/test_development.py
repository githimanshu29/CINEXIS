"""Only load the development split during CI."""

from app.evaluation.development import _unsupported, cases, development
from app.schemas.mission_schema import MissionPreview
from app.services.mission_service import preview


def test_locked_development_missions_and_rubrics():
    suite = cases()
    assert [case.id for case in suite] == [f"D{i:02}" for i in range(1, 11)]
    assert all(set(c.relevant) <= set(c.allowed) for c in suite)
    reports = development()
    for case in reports:
        for method in ("direct", "routed"):
            result = case[method]
            assert result["valid_ids"] == result["hard_passes"] == len(result["ids"]) <= 5
            assert result["tools_correct"] and result["external_calls"] == 0
            assert not result["hard_failures"] and not result["unsupported"]
            assert result["fixture_reads"] <= 10
    scarce = reports[3]
    assert scarce["unique_to_agents"] == [307, 308, 309]
    assert reports[6]["routed"]["eligible_coverage"] is None
    assert reports[6]["routed"]["ids"] == []
    # Preserve a known relevance miss for the diagnosis instead of tuning to this case.
    assert reports[8]["routed"]["missed_relevant"] == [308]


def test_grader_detects_another_films_reference():
    card = preview(MissionPreview(intent="investigation")).results[0]
    assert not _unsupported(card)
    card.evidence.append("302/keyword/12")
    assert _unsupported(card) == ["302/keyword/12"]
