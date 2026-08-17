from aurex.strategy_coordinator.conflicts import resolve
from aurex.strategy_coordinator.filters import ProposalFilter
from aurex.strategy_coordinator.models import (
    CoordinatorDecision,
    CoordinatorResult,
    ProposalRanking,
    TradeProposalScore,
)
from aurex.strategy_coordinator.scoring import ProposalScorer


class StrategyCoordinator:
    def __init__(self, priorities=None, max_per_symbol=2, proposal_filter=None, metrics=None):
        self.scorer = ProposalScorer(priorities)
        self.max_per_symbol = max_per_symbol
        self.filter = proposal_filter or ProposalFilter()
        self.metrics = metrics

    def coordinate(self, proposals):
        seen = set()
        valid = []
        rejected_decisions = []
        for proposal in proposals:
            reason = self.filter.reason(proposal, seen)
            key = (
                proposal.strategy_id,
                proposal.symbol,
                proposal.direction,
                proposal.entry_price,
                proposal.stop_loss,
                proposal.take_profit,
            )
            if reason:
                rejected_decisions.append(
                    CoordinatorDecision(proposal=proposal, accepted=False, reason=reason)
                )
                continue
            seen.add(key)
            score, factors = self.scorer.score(proposal)
            valid.append(TradeProposalScore(proposal=proposal, score=score, factors=factors))

        accepted, rejected, alignments = resolve(valid, self.max_per_symbol)
        accepted = sorted(accepted, key=lambda item: (-item.score, item.proposal.strategy_id))
        rejected_decisions.extend(
            CoordinatorDecision(proposal=item.proposal, accepted=False, reason=reason)
            for item, reason in rejected
        )
        if self.metrics:
            self.metrics.increment("coordinator_rejections", len(rejected_decisions))
            self.metrics.increment(
                "coordinator_directional_conflicts",
                sum(item.reason == "directional_conflict" for item in rejected_decisions),
            )

        accepted_proposals = tuple(
            self._with_alignment(item.proposal, alignments[item.proposal.symbol])
            for item in accepted
        )
        return CoordinatorResult(
            accepted_proposals=accepted_proposals,
            rejected_decisions=tuple(rejected_decisions),
            ranking=ProposalRanking(scores=tuple(sorted(valid, key=lambda item: -item.score))),
            winning_strategies=tuple(item.strategy_id for item in accepted_proposals),
            overall_confidence=(
                sum(item.confidence_hint for item in accepted_proposals) / len(accepted_proposals)
                if accepted_proposals
                else 0
            ),
        )

    @staticmethod
    def _with_alignment(proposal, alignment):
        metadata = dict(proposal.metadata)
        metadata["strategy_alignment"] = alignment
        return proposal.model_copy(update={"metadata": metadata})
