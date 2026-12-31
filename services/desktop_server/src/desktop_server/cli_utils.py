import logging
import warnings

from rich.console import Console
from rich.logging import RichHandler

_console: Console | None = None


def get_console(width: int = 89) -> Console:
    global _console
    if _console is None:
        _console = Console(width=width)
    return _console


def setup_logging(width: int = 89) -> None:
    """Configure root logging with a RichHandler."""
    global _console
    _console = Console(width=width)
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=_console)],
    )


def ignore_user_warnings() -> None:
    warnings.filterwarnings("ignore", category=UserWarning)
