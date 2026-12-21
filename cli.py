"""Interactive command-line interface."""
import csv
import getpass
import sys

from . import database
from .bank import Bank, BankError, fmt

LINE = "=" * 52


def ask(prompt: str) -> str:
    return input(prompt).strip()


def show_history(bank: Bank, acc: str) -> None:
    rows = bank.history(acc)
    if not rows:
        print("No transactions yet.")
        return
    print(f"{'Date':<20}{'Type':<14}{'Amount':>10}{'Balance':>12}")
    for r in rows:
        print(f"{r['created_at']:<20}{r['type']:<14}{fmt(r['amount_minor']):>10}"
              f"{fmt(r['balance_after_minor']):>12}")


def export_statement(bank: Bank, acc: str) -> None:
    path = f"statement_{acc}.csv"
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "type", "amount", "balance_after", "counterparty"])
        for r in reversed(bank.history(acc, limit=10_000)):
            w.writerow([r["created_at"], r["type"], fmt(r["amount_minor"]).replace(",", ""),
                        fmt(r["balance_after_minor"]).replace(",", ""), r["counterparty"] or ""])
    print(f"Statement saved to {path}")


def account_menu(bank: Bank, acc: str) -> None:
    while True:
        print(f"\n{LINE}\n Account {acc}\n{LINE}")
        print(" 1. Balance        5. Transaction history")
        print(" 2. Deposit        6. Export statement (CSV)")
        print(" 3. Withdraw       7. Change PIN")
        print(" 4. Transfer       8. Close account")
        print(" 0. Logout")
        choice = ask("Choose: ")
        try:
            if choice == "1":
                print(f"Balance: {fmt(bank.balance(acc))}")
            elif choice == "2":
                print(f"New balance: {fmt(bank.deposit(acc, ask('Amount: ')))}")
            elif choice == "3":
                print(f"New balance: {fmt(bank.withdraw(acc, ask('Amount: ')))}")
            elif choice == "4":
                to = ask("Recipient account number: ")
                print(f"New balance: {fmt(bank.transfer(acc, to, ask('Amount: ')))}")
            elif choice == "5":
                show_history(bank, acc)
            elif choice == "6":
                export_statement(bank, acc)
            elif choice == "7":
                bank.change_pin(acc, getpass.getpass("Current PIN: "), getpass.getpass("New PIN: "))
                print("PIN changed.")
            elif choice == "8":
                if ask("Type YES to close this account: ") == "YES":
                    bank.close_account(acc, getpass.getpass("PIN: "))
                    print("Account closed.")
                    return
            elif choice == "0":
                return
            else:
                print("Invalid choice.")
        except BankError as e:
            print(f"Error: {e}")


def main(db_path: str = "bank.db") -> None:
    bank = Bank(database.connect(db_path))
    while True:
        print(f"\n{LINE}\n BANK MANAGEMENT SYSTEM\n{LINE}")
        print(" 1. Create account\n 2. Login\n 0. Exit")
        choice = ask("Choose: ")
        try:
            if choice == "1":
                acc = bank.create_account(
                    ask("Full name: "), ask("Email: "), getpass.getpass("Set PIN (4-6 digits): "),
                    ask("Opening deposit (optional): ") or "0")
                print(f"Account created. Your account number is {acc}")
            elif choice == "2":
                acc = ask("Account number: ")
                bank.authenticate(acc, getpass.getpass("PIN: "))
                account_menu(bank, acc)
            elif choice == "0":
                print("Goodbye.")
                sys.exit(0)
            else:
                print("Invalid choice.")
        except BankError as e:
            print(f"Error: {e}")
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye.")
            sys.exit(0)
