from fastapi.testclient import TestClient

from app.main import app


def test_flow():
    with TestClient(app) as c:
        assert c.get("/api/health").json()["parts"] > 0

        r = c.post("/api/build", json={"budget": 100000, "purpose": "gaming"})
        assert r.status_code == 200 and r.json()["total_price"] <= 100000
        build = r.json()

        assert c.post("/api/build", json={"budget": 5000}).status_code == 422
        err = c.post("/api/build", json={"budget": 15000, "purpose": "gaming", "need_os": True, "need_peripherals": True})
        assert err.status_code == 422 and "минимум" in err.json()["error"]

        r = c.post("/api/auth/register", json={"email": "A@b.ru", "password": "secret1", "name": "Аня"})
        assert r.status_code == 200
        tok = r.json()["token"]
        H = {"Authorization": f"Bearer {tok}"}
        assert c.post("/api/auth/register", json={"email": "a@b.ru", "password": "secret1", "name": "x"}).status_code == 409
        assert c.post("/api/auth/login", json={"email": "a@b.ru", "password": "wrong"}).status_code == 401
        assert c.get("/api/auth/me").status_code == 401

        avatar = "data:image/jpeg;base64,/9j/AAAA"
        r = c.patch("/api/auth/me", headers=H, json={"name": "Анна", "avatar": avatar})
        assert r.json()["user"]["avatar"] == avatar and r.json()["user"]["name"] == "Анна"
        assert c.patch("/api/auth/me", headers=H, json={"avatar": "http://evil"}).status_code == 422

        r = c.post("/api/builds", headers=H, json={"summary": build["summary"], "total_price": build["total_price"],
                                                    "budget": 100000, "components": build["components"]})
        bid = r.json()["id"]
        lst = c.get("/api/builds", headers=H).json()
        assert len(lst) == 1 and lst[0]["id"] == bid and lst[0]["components"]

        assert c.post("/api/auth/password", headers=H, json={"old_password": "nope12", "new_password": "newpass1"}).status_code == 400
        assert c.post("/api/auth/password", headers=H, json={"old_password": "secret1", "new_password": "newpass1"}).status_code == 200
        assert c.post("/api/auth/login", json={"email": "a@b.ru", "password": "newpass1"}).status_code == 200

        assert c.delete(f"/api/builds/{bid}", headers=H).status_code == 200
        assert c.delete(f"/api/builds/{bid}", headers=H).status_code == 404
        assert c.delete("/api/auth/me", headers=H).status_code == 200
        assert c.get("/api/auth/me", headers=H).status_code == 401
