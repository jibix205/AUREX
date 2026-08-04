"""Console entry point for AUREX."""

from aurex.bootstrap import ApplicationBootstrap


def main() -> None:
    """Start the foundation bootstrap and validate the local runtime."""
    ApplicationBootstrap().run()


if __name__ == "__main__":
    main()
