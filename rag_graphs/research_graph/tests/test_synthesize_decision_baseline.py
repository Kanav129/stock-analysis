"""Same-day deep starts from the morning marks and can still change the score."""
from unittest.mock import patch

from rag_graphs.research_graph.nodes.synthesize_decision import (
    DecisionOutput,
    DimensionRating,
    morning_baseline_instructions,
    synthesize_decision,
)
from rag_graphs.research_graph.tests.test_synthesize_decision_priors import _base_state


def _dim(level: int) -> DimensionRating:
    return DimensionRating(bearish=["risk"], bullish=["support"], score_1_to_5=level)


def _nvda_deep_decision() -> DecisionOutput:
    """fund 4 val 4 setup 2 mom 2 sent 3 hold → composite +8, not the morning +50."""
    return DecisionOutput(
        bearish_factors=["broken tape", "prior miss"],
        bullish_factors=["growth", "cheap multiple"],
        fundamental_health=_dim(4),
        valuation=_dim(4),
        this_week_setup=_dim(2),
        technical_momentum=_dim(2),
        sentiment_and_news=_dim(3),
        this_week_action="hold",
        reasoning="HOLD is still the this-week call after the debate.",
        key_drivers=["tape"],
        supporting_headlines=["debate hold"],
        entry=None,
        stop=None,
        target=None,
        position_note="Maintain the existing position.",
        posture="Hold the existing position.",
    )


def test_morning_baseline_without_marks_does_not_invent_them():
    text = morning_baseline_instructions({"score": 12, "levels": None})
    assert "Core score +12" in text
    assert "were not on the core report" in text
    assert "fund 3" not in text


def _morning_baseline(**overrides):
    baseline = {
        "score": 50,
        "levels": {
            "fundamental_health": 5,
            "valuation": 5,
            "this_week_setup": 3,
            "technical_momentum": 2,
            "sentiment_and_news": 4,
        },
    }
    baseline.update(overrides)
    return baseline


@patch("rag_graphs.research_graph.nodes.synthesize_decision.desk_scores_markdown_for", return_value="")
@patch("rag_graphs.research_graph.nodes.synthesize_decision._call_decision_llm")
@patch(
    "rag_graphs.research_graph.nodes.synthesize_decision.portfolio_markdown_for",
    return_value="## Personal Portfolio\n- held",
)
@patch(
    "services.analysis_knowledge_service.analysis_knowledge_service.priors_for_deep",
    return_value="",
)
def test_same_day_deep_amends_score_and_flags_a_large_jump(
    _priors, _port, mock_llm, _desk
):
    captured: dict = {}

    def _fake(prompt, inputs):
        captured["rendered"] = prompt.format(**inputs)
        return _nvda_deep_decision(), "qwen3.8-max"

    mock_llm.side_effect = _fake
    out = synthesize_decision(
        _base_state(
            report_type="deep",
            live_price=130.87,
            sentiment_data={"stocktwits": {"bullish_pct": 50}},
            core_baseline=_morning_baseline(),
        )
    )

    rendered = captured["rendered"]
    assert "Morning core baseline" in rendered
    assert "fund 5" in rendered
    assert "val 5" in rendered
    assert "setup 3" in rendered
    assert "mom 2" in rendered
    assert "sent 4" in rendered
    assert "+50" in rendered
    assert "contradicts" in rendered
    assert "Sentiment: 50" in rendered
    assert out["score"] == 8
    assert out["rating"] == "HOLD"
    assert "core +50" in out["reasoning"]
    assert "deep +8" in out["reasoning"]
    assert "fund 5→4" in out["reasoning"]
    assert "val 5→4" in out["reasoning"]
    assert "setup 3→2" in out["reasoning"]
    assert "sent 4→3" in out["reasoning"]


@patch("rag_graphs.research_graph.nodes.synthesize_decision.desk_scores_markdown_for", return_value="")
@patch("rag_graphs.research_graph.nodes.synthesize_decision._call_decision_llm")
@patch(
    "rag_graphs.research_graph.nodes.synthesize_decision.portfolio_markdown_for",
    return_value="## Personal Portfolio\n- held",
)
@patch(
    "services.analysis_knowledge_service.analysis_knowledge_service.priors_for_deep",
    return_value="",
)
def test_same_day_deep_within_15_points_has_no_jump_note(
    _priors, _port, mock_llm, _desk
):
    mock_llm.return_value = (_nvda_deep_decision(), "qwen3.8-max")
    out = synthesize_decision(
        _base_state(
            report_type="deep",
            live_price=130.87,
            core_baseline=_morning_baseline(score=8),
        )
    )
    assert out["score"] == 8
    assert "Same-day jump" not in out["reasoning"]


@patch("rag_graphs.research_graph.nodes.synthesize_decision.desk_scores_markdown_for", return_value="")
@patch("rag_graphs.research_graph.nodes.synthesize_decision._call_decision_llm")
@patch(
    "rag_graphs.research_graph.nodes.synthesize_decision.portfolio_markdown_for",
    return_value="## Personal Portfolio\n- held",
)
@patch(
    "services.analysis_knowledge_service.analysis_knowledge_service.priors_for_deep",
    return_value="",
)
def test_fresh_deep_without_a_morning_core_omits_the_baseline(
    _priors, _port, mock_llm, _desk
):
    captured: dict = {}

    def _fake(prompt, inputs):
        captured["rendered"] = prompt.format(**inputs)
        return _nvda_deep_decision(), "qwen3.8-max"

    mock_llm.side_effect = _fake
    out = synthesize_decision(_base_state(report_type="deep", live_price=130.87))
    assert "Morning core baseline" not in captured["rendered"]
    assert "Same-day jump" not in out["reasoning"]
    assert out["score"] == 8
