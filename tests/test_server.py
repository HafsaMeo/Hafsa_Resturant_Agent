from fastapi.testclient import TestClient
from pydantic_ai.models.test import TestModel

import server
from app.agent import Chat, Deps
from app.db import Store


def test_website_menu_and_chat(tmp_path, monkeypatch):
    model = TestModel(call_tools=[], custom_output_text="Walaikum salam")
    monkeypatch.setattr(server, "new_chat",
                        lambda: Chat(model, Deps(store=Store(tmp_path / "t.db"))))
    client = TestClient(server.app)
    assert "Hafsa Restaurant" in client.get("/").text
    assert sum(len(g["items"]) for g in client.get("/api/menu").json()) > 100
    first = client.post("/api/chat", json={"message": "salam"}).json()
    again = client.post("/api/chat", json={"message": "hi", "session_id": first["session_id"]})
    assert first["reply"] == "Walaikum salam"
    assert again.json()["session_id"] == first["session_id"]
    assert client.post("/api/chat", json={"message": ""}).status_code == 422
