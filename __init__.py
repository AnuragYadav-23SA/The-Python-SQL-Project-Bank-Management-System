"""Bank Management System: a secure, SQLite-backed command-line banking app."""
from .bank import Bank, BankError

__all__ = ["Bank", "BankError"]
__version__ = "1.0.0"
