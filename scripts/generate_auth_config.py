"""Print a password hash configuration for private Streamlit Secrets."""
import getpass
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from utils.auth import DEFAULT_ITERATIONS, hash_password  # noqa: E402


def main():
    username = input("Admin username [be2rosh]: ").strip() or "be2rosh"
    password = getpass.getpass("Admin password (input hidden): ")
    confirmation = getpass.getpass("Confirm password: ")
    if not password or password != confirmation:
        raise SystemExit("Passwords are blank or do not match. No configuration generated.")

    salt, password_hash = hash_password(password, DEFAULT_ITERATIONS)
    print("\nCopy this block into your private Streamlit Secrets:\n")
    print("[auth]")
    print(f"username = {json.dumps(username)}")
    print(f"password_salt = {json.dumps(salt)}")
    print(f"password_hash = {json.dumps(password_hash)}")
    print(f"iterations = {DEFAULT_ITERATIONS}")


if __name__ == "__main__":
    main()
