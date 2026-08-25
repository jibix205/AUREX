from aurex.recovery import RecoveryPolicy


def test_policy_defaults_are_safe_and_deterministic():
 p=RecoveryPolicy();assert p.max_retries==3 and p.backoff_multiplier==2
