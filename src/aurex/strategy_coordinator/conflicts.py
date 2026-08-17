"""Resolve strategy proposals into one coherent direction per symbol."""


def resolve(scores, max_per_symbol):
    by_symbol = {}
    for score in scores:
        by_symbol.setdefault(score.proposal.symbol, []).append(score)

    accepted = []
    rejected = []
    alignments = {}
    for symbol, items in by_symbol.items():
        by_direction = {}
        for item in items:
            by_direction.setdefault(item.proposal.direction, []).append(item)

        ranked_directions = sorted(
            by_direction.items(),
            key=lambda pair: (
                -sum(item.score for item in pair[1]),
                -max(item.score for item in pair[1]),
                pair[0],
            ),
        )
        winning_direction, winning_items = ranked_directions[0]
        direction_scores = {
            direction: sum(item.score for item in direction_items)
            for direction, direction_items in by_direction.items()
        }
        supporters = tuple(
            item.proposal.strategy_id
            for item in sorted(
                winning_items,
                key=lambda item: (-item.score, item.proposal.strategy_id),
            )
        )
        alignments[symbol] = {
            "direction": winning_direction,
            "supporters": supporters,
            "support_count": len(supporters),
            "proposal_count": len(items),
            "direction_scores": direction_scores,
        }

        ordered = sorted(winning_items, key=lambda item: (-item.score, item.proposal.strategy_id))
        accepted.extend(ordered[:max_per_symbol])
        rejected.extend((item, "symbol_proposal_limit") for item in ordered[max_per_symbol:])
        for direction, direction_items in ranked_directions[1:]:
            rejected.extend((item, "directional_conflict") for item in direction_items)

    return accepted, rejected, alignments
