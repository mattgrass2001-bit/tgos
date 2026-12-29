"""Puts TGOS's look on. Anaconda loads every file in here before it shows its first page, and lets only an ImportError pass: whatever else is wrong with the look must not end the installer."""
from pyanaconda.anaconda_loggers import get_module_logger

__all__ = []
try:
    import org_tgos_look.look  # noqa: F401  pylint: disable=unused-import
except Exception:  # pylint: disable=broad-except
    get_module_logger(__name__).exception("TGOS: the installer goes on without the look")
