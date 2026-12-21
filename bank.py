"""Core banking logic. Money is stored as integer minor units (paise) to avoid
floating-point errors."""
import re
import secrets
import sqlite3
from decimal import Decimal, InvalidOperation

from . import security

MAX_ATTEMPTS = 3
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class BankError(Exception):
    """Base class for all expected banking errors."""


class ValidationError(BankError): ...
class AuthError(BankError): ...
class InsufficientFunds(BankError): ...
class NotFound(BankError): ...


def to_minor(value) -> int:
    """Convert a user-entered amount (e.g. '250.75') to integer paise."""
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValidationError("Amount must be a number.")
    if not amount.is_finite() or amount <= 0:
        raise ValidationError("Amount must be greater than zero.")
    if amount != amount.quantize(Decimal("0.01")):
        raise ValidationError("Amount can have at most 2 decimal places.")
    return int(amount * 100)


def fmt(minor: int) -> str:
    return f"{minor / 100:,.2f}"


class Bank:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ---------- helpers ----------
    def _get(self, account_no: str) -> sqlite3.Row:
        row = self.conn.execute(
            "SELECT * FROM accounts WHERE account_no = ? AND is_active = 1", (account_no,)
        ).fetchone()
        if not row:
            raise NotFound("Account not found.")
        return row

    def _log(self, account_id, tx_type, amount, balance_after, counterparty=None):
        self.conn.execute(
            "INSERT INTO transactions (account_id, type, amount_minor, balance_after_minor,"
            " counterparty) VALUES (?, ?, ?, ?, ?)",
            (account_id, tx_type, amount, balance_after, counterparty),
        )

    def _new_account_no(self) -> str:
        while True:
            no = "".join(secrets.choice("0123456789") for _ in range(10))
            if not self.conn.execute("SELECT 1 FROM accounts WHERE account_no=?", (no,)).fetchone():
                return no

    # ---------- accounts ----------
    def create_account(self, name: str, email: str, pin: str, opening_deposit="0") -> str:
        name, email = name.strip(), email.strip().lower()
        if len(name) < 2:
            raise ValidationError("Name must be at least 2 characters.")
        if not _EMAIL_RE.match(email):
            raise ValidationError("Invalid email address.")
        if not security.validate_pin(pin):
            raise ValidationError("PIN must be 4 to 6 digits.")
        deposit = 0 if str(opening_deposit).strip() in ("", "0") else to_minor(opening_deposit)
        account_no = self._new_account_no()
        try:
            with self.conn:
                cur = self.conn.execute(
                    "INSERT INTO accounts (account_no, name, email, pin_hash, balance_minor)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (account_no, name, email, security.hash_pin(pin), deposit),
                )
                if deposit:
                    self._log(cur.lastrowid, "DEPOSIT", deposit, deposit, "Opening deposit")
        except sqlite3.IntegrityError:
            raise ValidationError("An account with this email already exists.")
        return account_no

    def authenticate(self, account_no: str, pin: str) -> sqlite3.Row:
        row = self._get(account_no)
        if row["is_locked"]:
            raise AuthError("Account is locked after too many failed attempts.")
        if security.verify_pin(pin, row["pin_hash"]):
            with self.conn:
                self.conn.execute("UPDATE accounts SET failed_attempts=0 WHERE id=?", (row["id"],))
            return row
        attempts = row["failed_attempts"] + 1
        locked = int(attempts >= MAX_ATTEMPTS)
        with self.conn:
            self.conn.execute(
                "UPDATE accounts SET failed_attempts=?, is_locked=? WHERE id=?",
                (attempts, locked, row["id"]),
            )
        if locked:
            raise AuthError("Too many failed attempts. Account locked.")
        raise AuthError(f"Incorrect PIN. {MAX_ATTEMPTS - attempts} attempt(s) left.")

    def unlock(self, account_no: str) -> None:
        """Administrative action: unlock an account."""
        with self.conn:
            self.conn.execute(
                "UPDATE accounts SET is_locked=0, failed_attempts=0 WHERE account_no=?",
                (account_no,),
            )

    def change_pin(self, account_no: str, old_pin: str, new_pin: str) -> None:
        row = self.authenticate(account_no, old_pin)
        if not security.validate_pin(new_pin):
            raise ValidationError("PIN must be 4 to 6 digits.")
        with self.conn:
            self.conn.execute(
                "UPDATE accounts SET pin_hash=? WHERE id=?", (security.hash_pin(new_pin), row["id"])
            )

    def close_account(self, account_no: str, pin: str) -> None:
        row = self.authenticate(account_no, pin)
        if row["balance_minor"] != 0:
            raise ValidationError("Withdraw the remaining balance before closing the account.")
        with self.conn:
            self.conn.execute("UPDATE accounts SET is_active=0 WHERE id=?", (row["id"],))

    # ---------- money ----------
    def balance(self, account_no: str) -> int:
        return self._get(account_no)["balance_minor"]

    def deposit(self, account_no: str, amount) -> int:
        minor = to_minor(amount)
        with self.conn:
            row = self._get(account_no)
            new_bal = row["balance_minor"] + minor
            self.conn.execute("UPDATE accounts SET balance_minor=? WHERE id=?", (new_bal, row["id"]))
            self._log(row["id"], "DEPOSIT", minor, new_bal)
        return new_bal

    def withdraw(self, account_no: str, amount) -> int:
        minor = to_minor(amount)
        with self.conn:
            row = self._get(account_no)
            if minor > row["balance_minor"]:
                raise InsufficientFunds("Insufficient balance.")
            new_bal = row["balance_minor"] - minor
            self.conn.execute("UPDATE accounts SET balance_minor=? WHERE id=?", (new_bal, row["id"]))
            self._log(row["id"], "WITHDRAWAL", minor, new_bal)
        return new_bal

    def transfer(self, from_no: str, to_no: str, amount) -> int:
        if from_no == to_no:
            raise ValidationError("Cannot transfer to the same account.")
        minor = to_minor(amount)
        with self.conn:  # single atomic transaction: both sides succeed or neither does
            src, dst = self._get(from_no), self._get(to_no)
            if minor > src["balance_minor"]:
                raise InsufficientFunds("Insufficient balance.")
            src_bal, dst_bal = src["balance_minor"] - minor, dst["balance_minor"] + minor
            self.conn.execute("UPDATE accounts SET balance_minor=? WHERE id=?", (src_bal, src["id"]))
            self.conn.execute("UPDATE accounts SET balance_minor=? WHERE id=?", (dst_bal, dst["id"]))
            self._log(src["id"], "TRANSFER_OUT", minor, src_bal, to_no)
            self._log(dst["id"], "TRANSFER_IN", minor, dst_bal, from_no)
        return src_bal

    def history(self, account_no: str, limit: int = 20) -> list:
        row = self._get(account_no)
        return self.conn.execute(
            "SELECT * FROM transactions WHERE account_id=? ORDER BY id DESC LIMIT ?",
            (row["id"], limit),
        ).fetchall()
