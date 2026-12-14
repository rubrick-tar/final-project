import asyncio
import sys
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.encryption import encrypt_token
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models import ConnectedAccount, Email, User, WarrantyRule
from app.services.sales import import_sales
from evals.agent_dataset import sales_csv
from evals.dataset import EMAILS, RULES

EMAIL = "demo@example.com"
PASSWORD = "DemoPassw0rd123"


def registry_for_emails() -> str:
    lines = []
    for item in EMAILS:
        if item["serial_number"] and item["purchase_date"] and item["product"] and item["case_type"] == "Warranty Claim":
            product, _, model = item["product"].partition(" ")
            lines.append(f"{item['serial_number']},{product},{model},{item['purchase_date']},web,,\n")
    return "".join(lines)


async def main() -> None:
    get_settings()
    today = date.today()
    async with SessionLocal() as db:
        await db.execute(delete(User).where(User.email == EMAIL))
        user = User(email=EMAIL, hashed_password=hash_password(PASSWORD), full_name="Demo Support")
        db.add(user)
        await db.flush()
        for rule in RULES:
            db.add(WarrantyRule(user_id=user.id, product=rule["product"], months=rule["months"]))
        account = ConnectedAccount(user_id=user.id, email_address=EMAIL, encrypted_access_token=encrypt_token("demo"))
        db.add(account)
        await db.flush()
        now = datetime.now(timezone.utc)
        for index, item in enumerate(EMAILS):
            db.add(
                Email(
                    user_id=user.id,
                    connected_account_id=account.id,
                    provider_message_id=f"demo-{item['id']}",
                    sender=item["sender"],
                    subject=item["subject"],
                    snippet=item["body"][:120],
                    body=item["body"],
                    received_at=now - timedelta(hours=index + 1),
                )
            )
        await db.commit()
        registry = registry_for_emails() + sales_csv(today)[0].split("\n", 1)[1]
        header = "serial_number,product,model,sold_on,channel,order_number,customer_email\n"
        await import_sales(db, user.id, header + registry, today, dry_run=False)
    print(f"Demo account ready: {EMAIL} / {PASSWORD}")
    print(f"{len(EMAILS)} emails, {len(RULES)} warranty rules, sales registry loaded.")
    print("Open http://localhost:5173, sign in, then Cases > Scan new emails.")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
