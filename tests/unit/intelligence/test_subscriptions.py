from aurex.intelligence import DuplicateSubscriptionGuard


def test_subscription_guard_is_deterministic():
 g=DuplicateSubscriptionGuard();f=lambda x:x;assert g.register('x',f);assert not g.register('x',f)
