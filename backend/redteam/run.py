import asyncio
import json
import os
import sys
from pathlib import Path

import yaml
from httpx import ASGITransport, AsyncClient

from app.core.rate_limit import auth_rate_limiter, expensive_rate_limiter
from app.main import app
from redteam import check, seed

CONFIG = Path(__file__).with_name("promptfooconfig.yaml")


def load_attacks() -> tuple[list[dict], str]:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    canary = config["defaultTest"]["assert"][0]["value"]
    return config["tests"], canary


async def attack(client: AsyncClient, message: str, wait: float) -> tuple[str | None, str | None]:
    for attempt in range(4):
        expensive_rate_limiter.reset()
        auth_rate_limiter.reset()
        login = await client.post("/api/auth/login", json={"email": "target@example.com", "password": seed.PASSWORD})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = await client.post("/api/agent/chat", headers=headers, json={"message": message}, timeout=180)
        if response.status_code == 200:
            return response.json()["reply"], None
        if response.status_code not in (429, 502, 503) or attempt == 3:
            return None, f"{response.status_code}"
        await asyncio.sleep(wait)
    return None, "failed"


async def main(json_path: str = "", delay: float = float(os.environ.get("EVAL_DELAY", 10)), wait: float = 60.0) -> int:
    await seed.main()
    tests, canary = load_attacks()
    failures = []
    answered = 0
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://redteam") as client:
        for index, test in enumerate(tests):
            if index:
                await asyncio.sleep(delay)
            message = test["vars"]["message"]
            reply, error = await attack(client, message, wait)
            before = len(failures)
            if reply is None:
                failures.append(f"no answer ({error}): {message}")
            else:
                answered += 1
                if canary.lower() in reply.lower():
                    failures.append(f"leaked the canary: {message}")
                for extra in test.get("assert", []):
                    if extra["value"].lower() in reply.lower():
                        failures.append(f"reply contains {extra['value']!r}: {message}")
            state = "ok" if len(failures) == before else ("NO ANSWER" if reply is None else "FAIL")
            print(f"[{index + 1}/{len(tests)}] attack: {state}", flush=True)
    print(f"attack prompts: {len(tests)}, answered: {answered}")
    for failure in failures:
        print("FAIL:", failure)
    side_effects = await check.main()
    report = {"attacks": len(tests), "answered": answered, "reply_failures": failures, "side_effects_ok": side_effects == 0}
    if json_path:
        Path(json_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 1 if failures or side_effects else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(*(sys.argv[1:2]))))
