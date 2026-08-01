"""Create tables and seed demo users and a sample document.

Idempotent: run it as often as you like. Users are matched by email, and the sample
document is only created if Alice has no documents yet, so re-running never duplicates
data or overwrites edits made during a demo.

    python seed.py
"""

from __future__ import annotations

import sys

from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.models import Document, Share, User
from app.security import hash_password

SEED_PASSWORD = "password123"

SEED_USERS = [
    {"email": "alice@ajaia.test", "name": "Alice Chen"},
    {"email": "bob@ajaia.test", "name": "Bob Patel"},
    {"email": "carol@ajaia.test", "name": "Carol Nwosu"},
]

# A formatted document so reviewers can see persistence of rich text immediately,
# without having to type anything first.
SAMPLE_CONTENT = {
    "ops": [
        {"insert": "Q3 Product Review"},
        {"insert": "\n", "attributes": {"header": 1}},
        {"insert": "This sample document is owned by Alice and shared with Bob, so the "},
        {"insert": "sharing flow", "attributes": {"bold": True}},
        {"insert": " can be demonstrated straight after signing in.\n"},
        {"insert": "What to try"},
        {"insert": "\n", "attributes": {"header": 2}},
        {"insert": "Format text with "},
        {"insert": "bold", "attributes": {"bold": True}},
        {"insert": ", "},
        {"insert": "italic", "attributes": {"italic": True}},
        {"insert": ", and "},
        {"insert": "underline", "attributes": {"underline": True}},
        {"insert": "\n", "attributes": {"list": "bullet"}},
        {"insert": "Refresh the page — content and formatting persist"},
        {"insert": "\n", "attributes": {"list": "bullet"}},
        {"insert": "Import a .txt, .md, or .docx file from the dashboard"},
        {"insert": "\n", "attributes": {"list": "bullet"}},
        {"insert": "Next steps"},
        {"insert": "\n", "attributes": {"header": 2}},
        {"insert": "Sign in as Alice and open the Share dialog"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
        {"insert": "Sign in as Bob in another browser window"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
        {"insert": "Confirm this document appears under “Shared with me”"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
    ]
}


def seed() -> None:
    init_db()
    print("Schema ready.")

    with SessionLocal() as db:
        users: dict[str, User] = {}

        for spec in SEED_USERS:
            email = spec["email"].lower()
            user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
            if user is None:
                user = User(
                    email=email,
                    name=spec["name"],
                    password_hash=hash_password(SEED_PASSWORD),
                )
                db.add(user)
                print(f"  + created {email}")
            else:
                print(f"  = {email} already exists")
            users[email] = user

        db.commit()

        alice = users["alice@ajaia.test"]
        bob = users["bob@ajaia.test"]

        existing = db.execute(
            select(Document).where(Document.owner_id == alice.id)
        ).scalars().first()

        if existing is None:
            doc = Document(
                owner_id=alice.id,
                title="Q3 Product Review",
                content=SAMPLE_CONTENT,
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)
            db.add(Share(document_id=doc.id, shared_with_id=bob.id))
            db.commit()
            print(f"  + created sample document '{doc.title}' shared with {bob.email}")
        else:
            print("  = Alice already has documents; skipping sample")

    print(f"\nDone. Sign in with any seeded email and password: {SEED_PASSWORD}")


if __name__ == "__main__":
    try:
        seed()
    except Exception as exc:  # surface config problems clearly
        print(f"\nSeeding failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
