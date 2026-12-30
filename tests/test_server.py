from nextcloud_mcp.server import BearerAuthMiddleware


async def test_bearer_auth_rejects_missing_token():
    called = False

    async def app(scope, receive, send):
        nonlocal called
        called = True

    middleware = BearerAuthMiddleware(app, "secret")
    messages = []

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        messages.append(message)

    await middleware({"type": "http", "headers": []}, receive, send)
    assert called is False
    assert messages[0]["status"] == 401


async def test_bearer_auth_accepts_valid_token():
    called = False

    async def app(scope, receive, send):
        nonlocal called
        called = True

    middleware = BearerAuthMiddleware(app, "secret")
    scope = {
        "type": "http",
        "headers": [(b"authorization", b"Bearer secret")],
    }

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        pass

    await middleware(scope, receive, send)
    assert called is True
