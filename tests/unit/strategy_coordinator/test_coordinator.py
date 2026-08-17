from datetime import UTC, datetime

from aurex.core.contracts.strategy import TradeProposal
from aurex.strategy_coordinator import StrategyCoordinator


def p(i, d="BUY", c=0.5):
    return TradeProposal(
        strategy_id=i,
        symbol="XAUUSDC",
        direction=d,
        rationale="x",
        confidence_hint=c,
        timestamp=datetime.now(UTC),
        entry_price=1,
        stop_loss=0.5,
        take_profit=2,
        metadata={
            "confidence_score": str(c * 100),
            "risk_reward": "2",
            "atr": "1",
            "spread": "1",
        },
    )


def test_ranking_duplicates_conflicts_and_limit():
    result = StrategyCoordinator({"a": 1, "b": 2}, max_per_symbol=1).coordinate(
        [p("a", "BUY", 0.8), p("b", "SELL", 0.7), p("a", "BUY", 0.8)]
    )
    assert len(result.accepted_proposals) == 1
    assert result.accepted_proposals[0].strategy_id == "a"
    assert len(result.rejected_decisions) == 2


def test_directional_consensus_prefers_combined_strategy_support():
    result = StrategyCoordinator(max_per_symbol=1).coordinate(
        [p("trend", "BUY", 0.7), p("structure", "BUY", 0.6), p("reversal", "SELL", 0.9)]
    )
    assert len(result.accepted_proposals) == 1
    winner = result.accepted_proposals[0]
    assert winner.direction == "BUY"
    alignment = winner.metadata["strategy_alignment"]
    assert alignment["direction"] == "BUY"
    assert alignment["supporters"] == ("trend", "structure")
    assert alignment["support_count"] == 2 and alignment["proposal_count"] == 3
    assert [item.reason for item in result.rejected_decisions].count("directional_conflict") == 1


def test_aligned_strategies_remain_separate_proposals():
    result = StrategyCoordinator(max_per_symbol=2).coordinate(
        [p("trend", "BUY", 0.8), p("structure", "BUY", 0.7)]
    )

    assert [proposal.strategy_id for proposal in result.accepted_proposals] == [
        "trend",
        "structure",
    ]
    assert len({id(proposal) for proposal in result.accepted_proposals}) == 2
