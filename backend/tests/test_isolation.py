from app.core.security import decode_access_token

PASSWORD = "LongEnough123"


async def register_and_login(client, email):
    registered = (
        await client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    ).json()
    tokens = (
        await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    ).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    return registered, tokens, headers


async def test_each_token_returns_only_its_own_profile(client):
    alice, _, alice_headers = await register_and_login(client, "alice@example.com")
    bob, _, bob_headers = await register_and_login(client, "bob@example.com")

    alice_me = (await client.get("/api/users/me", headers=alice_headers)).json()
    bob_me = (await client.get("/api/users/me", headers=bob_headers)).json()

    assert alice_me["id"] == alice["id"]
    assert bob_me["id"] == bob["id"]
    assert alice_me["email"] == "alice@example.com"
    assert bob_me["email"] == "bob@example.com"


async def test_patch_by_one_user_does_not_change_another(client):
    _, _, alice_headers = await register_and_login(client, "alice@example.com")
    _, _, bob_headers = await register_and_login(client, "bob@example.com")

    await client.patch("/api/users/me", json={"full_name": "Alice Changed"}, headers=alice_headers)
    bob_me = (await client.get("/api/users/me", headers=bob_headers)).json()

    assert bob_me["full_name"] is None


async def test_password_change_does_not_revoke_another_users_session(client):
    _, _, alice_headers = await register_and_login(client, "alice@example.com")
    _, bob_tokens, _ = await register_and_login(client, "bob@example.com")

    await client.post(
        "/api/users/me/password",
        json={"current_password": PASSWORD, "new_password": "BrandNewPass456"},
        headers=alice_headers,
    )
    bob_refresh = await client.post("/api/auth/refresh", json={"refresh_token": bob_tokens["refresh_token"]})

    assert bob_refresh.status_code == 200


async def test_logout_does_not_affect_another_users_session(client):
    _, alice_tokens, _ = await register_and_login(client, "alice@example.com")
    _, bob_tokens, _ = await register_and_login(client, "bob@example.com")

    await client.post("/api/auth/logout", json={"refresh_token": alice_tokens["refresh_token"]})
    bob_refresh = await client.post("/api/auth/refresh", json={"refresh_token": bob_tokens["refresh_token"]})

    assert bob_refresh.status_code == 200


async def test_refreshed_token_keeps_the_same_user(client):
    alice, alice_tokens, _ = await register_and_login(client, "alice@example.com")
    await register_and_login(client, "bob@example.com")

    refreshed = (
        await client.post("/api/auth/refresh", json={"refresh_token": alice_tokens["refresh_token"]})
    ).json()

    assert decode_access_token(refreshed["access_token"]) == alice["id"]
