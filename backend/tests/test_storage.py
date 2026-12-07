from app.storage import SessionStore


def test_persistent_history(tmp_path):
    path = tmp_path / "sessions.sqlite"
    store = SessionStore(path)
    store.create("s1", "gemini", "ABC", "Paper")
    store.create("s2", "gemini")
    store.append("s1", "user", "问题", action="query_wiki", zotero_context={"item_key": "ABC"})
    store.append("s1", "assistant", "部分回答", thoughts=["思考"], tools=[{"name": "view_file"}])
    store.set_conversation("s1", "agy-id")

    store = SessionStore(path)
    assert [row["id"] for row in store.list("ABC")] == ["s1"]
    assert store.list()[0]["title"] == "问题"
    detail = store.get("s1")
    assert detail["cli_conversation_id"] == "agy-id"
    assert detail["messages"][1]["thoughts"] == ["思考"]
    assert store.rename("s1", "改名")
    assert store.get("s1")["title"] == "改名"
    assert store.delete("s1")
    assert store.get("s1") is None
