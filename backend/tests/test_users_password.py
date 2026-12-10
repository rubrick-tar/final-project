USER = {"email": "pwd@example.com", "password": "LongEnough123"}
NEW_PASSWORD = "BrandNewPass456"


async def register_and_login(client):
    await client.post("/api/auth/register", json=USER)
    tokens = (await client.post("/api/auth/login", json=USER)).json()
    return tokens, {"Authorization": f"Bearer {tokens['access_token']}"}


async def change(client, headers, current=USER["password"], new=NEW_PASSWORD):
    return await client.post(
        "/api/users/me/password",
        json={"current_password": current, "new_password": new},
        headers=headers,
    )


async def test_change_password_returns_no_content(client):
    _, headers = await register_and_login(client)

    response = await change(client, headers)

    assert response.status_code == 204


async def test_login_works_with_new_password_only(client):
    _, headers = await register_and_login(client)
    await change(client, headers)

    new_login = await client.post("/api/auth/login", json={**USER, "password": NEW_PASSWORD})
    old_login = await client.post("/api/auth/login", json=USER)

    assert new_login.status_code == 200
    assert old_login.status_code == 401


async def test_change_password_revokes_existing_refresh_tokens(client):
    tokens, headers = await register_and_login(client)
    await change(client, headers)

    response = await client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert response.status_code == 401


async def test_change_password_rejects_wrong_current_password(client):
    _, headers = await register_and_login(client)

    response = await change(client, headers, current="WrongPassword123")

    assert response.status_code == 400
    still_works = await client.post("/api/auth/login", json=USER)
    assert still_works.status_code == 200


async def test_change_password_rejects_weak_new_password(client):
    _, headers = await register_and_login(client)

    response = await change(client, headers, new="weakpassword")

    assert response.status_code == 422


async def test_change_password_rejects_same_password(client):
    _, headers = await register_and_login(client)

    response = await change(client, headers, new=USER["password"])

    assert response.status_code == 422


async def test_change_password_requires_authentication(client):
    response = await client.post(
        "/api/users/me/password",
        json={"current_password": USER["password"], "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 401
