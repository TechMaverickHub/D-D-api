async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert r.headers["x-request-id"]


async def test_ready_checks_database(client):
    r = await client.get("/health/ready")
    assert r.status_code == 200 and r.json()["database"] == "ok"


async def test_unknown_route_is_404(client):
    assert (await client.get("/nope")).status_code == 404
