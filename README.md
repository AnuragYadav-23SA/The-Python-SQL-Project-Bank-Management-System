# Bank Management System

A secure, SQLite-backed command-line banking application written in Python (standard library only, no dependencies).

## Features
- Account creation with validated name, email, and 4-6 digit PIN
- PINs hashed with PBKDF2-HMAC-SHA256 and a per-user salt (never stored in plain text)
- Account lockout after 3 failed login attempts
- Deposit, withdraw, and atomic account-to-account transfers (all-or-nothing)
- Money stored as integer paise, so there are no floating-point errors
- Transaction history and CSV statement export
- Change PIN and close account
- Unit tests covering core logic

## Project structure
```
bankms/
  bank.py       core business logic and custom exceptions
  database.py   SQLite connection and schema
  security.py   PIN hashing and validation
  cli.py        interactive menu
tests/
  test_bank.py  unit tests
```

## Run
Requires Python 3.8+.
```bash
python -m bankms
```

## Test
```bash
python -m unittest discover -s tests -v
```

## Design notes
- Every money operation runs inside a single SQLite transaction, so a failed transfer never leaves partial changes.
- A database `CHECK` constraint prevents negative balances as a second line of defense.
- Business logic is separate from the CLI, so a web frontend can reuse `Bank` directly.

## Author
Anurag Yadav
