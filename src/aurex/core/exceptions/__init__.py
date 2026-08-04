"""AUREX exception hierarchy."""


class AurexError(Exception):
    """Base exception for expected AUREX domain or infrastructure failures."""


class ConfigurationError(AurexError):
    """Raised when configuration is invalid or incompatible."""


class BrokerConnectionError(AurexError):
    """Raised when a broker adapter cannot establish or validate a connection."""


class SafetyGateError(AurexError):
    """Raised when an operation is rejected by a configured safety gate."""
