import unittest

from bankms import database
from bankms.bank import (AuthError, Bank, InsufficientFunds, NotFound, ValidationError)


class BankTests(unittest.TestCase):
    def setUp(self):
        self.bank = Bank(database.connect(":memory:"))
        self.a = self.bank.create_account("Alice", "alice@example.com", "1234", "1000")
        self.b = self.bank.create_account("Bob", "bob@example.com", "4321")

    def test_opening_deposit_and_balance(self):
        self.assertEqual(self.bank.balance(self.a), 100000)

    def test_deposit_withdraw(self):
        self.bank.deposit(self.a, "250.50")
        self.assertEqual(self.bank.withdraw(self.a, "50.50"), 120000)

    def test_overdraw_rejected(self):
        with self.assertRaises(InsufficientFunds):
            self.bank.withdraw(self.b, "1")

    def test_invalid_amounts(self):
        for bad in ("0", "-5", "abc", "1.234", "nan"):
            with self.assertRaises(ValidationError):
                self.bank.deposit(self.a, bad)

    def test_transfer_is_atomic(self):
        self.bank.transfer(self.a, self.b, "400")
        self.assertEqual(self.bank.balance(self.a), 60000)
        self.assertEqual(self.bank.balance(self.b), 40000)
        with self.assertRaises(InsufficientFunds):
            self.bank.transfer(self.a, self.b, "9999")
        self.assertEqual(self.bank.balance(self.a), 60000)

    def test_duplicate_email_and_bad_pin(self):
        with self.assertRaises(ValidationError):
            self.bank.create_account("Alice 2", "ALICE@example.com", "1234")
        with self.assertRaises(ValidationError):
            self.bank.create_account("Carl", "carl@example.com", "12")

    def test_lockout_after_three_failures(self):
        for _ in range(3):
            with self.assertRaises(AuthError):
                self.bank.authenticate(self.a, "0000")
        with self.assertRaises(AuthError):
            self.bank.authenticate(self.a, "1234")
        self.bank.unlock(self.a)
        self.bank.authenticate(self.a, "1234")

    def test_pin_is_hashed(self):
        stored = self.bank.conn.execute("SELECT pin_hash FROM accounts").fetchone()[0]
        self.assertNotIn("1234", stored)

    def test_change_pin_and_history(self):
        self.bank.change_pin(self.a, "1234", "5678")
        self.bank.authenticate(self.a, "5678")
        self.bank.deposit(self.a, "10")
        self.assertEqual(self.bank.history(self.a)[0]["type"], "DEPOSIT")

    def test_close_account(self):
        with self.assertRaises(ValidationError):
            self.bank.close_account(self.a, "1234")
        self.bank.close_account(self.b, "4321")
        with self.assertRaises(NotFound):
            self.bank.balance(self.b)


if __name__ == "__main__":
    unittest.main()
