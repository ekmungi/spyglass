"""The page agents' addresses: shapes, the stream, files, proposals, guards and the separation of conversations."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from spyglass_service.radar import attachments
from spyglass_service.radar.agents.standin import StandInEngine
from spyglass_service.radar.api import agents as agents_api
from spyglass_service.radar.api import assist as assist_api
from spyglass_service.radar.assist import threads
from spyglass_service.radar.profile import get_profile
from spyglass_service.radar.setup_state import NO_ENGINE_DETAIL

from .conftest import block, calls, proposal

PREFIX = "/api/radar"
CROSS_SITE = {"Sec-Fetch-Site": "cross-site"}
# What a browser sends for a page served from another port of this computer.
ANOTHER_PORT = {"Origin": "http://localhost:8080", "Sec-Fetch-Site": "same-site"}


def make_client(db, settings, replies: list[str] | None = None) -> TestClient:
    """A client on an app with the agents' and the assistant's routers; `replies` sets a stand-in."""
    app = FastAPI()
    app.include_router(agents_api.router, prefix=PREFIX)
    app.include_router(assist_api.router, prefix=PREFIX)
    app.state.engine, app.state.settings = db, settings
    if replies is not None:
        app.state.agent_engine = StandInEngine(replies)
    return TestClient(app)


def frames(response) -> list[dict]:
    """The data frames of a stream."""
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


def open_conversation(client, agent: str = "profile", new: bool = False) -> dict:
    """POST the thread address and return the conversation."""
    response = client.post(f"{PREFIX}/agents/{agent}/thread", json={"new": new} if new else {})
    assert response.status_code == 200, response.text
    return response.json()


def test_the_agents_are_listed_with_their_actions(db, settings):
    listed = make_client(db, settings).get(f"{PREFIX}/agents").json()
    assert [a["name"] for a in listed] == ["profile", "sources", "settings"]
    by_name = {a["name"]: a for a in listed}
    assert "read_web_page" not in by_name["settings"]["actions"]
    assert "profile_read" in by_name["sources"]["actions"] and by_name["profile"]["page"] == "profile"
    assert all(set(a) == {"name", "page", "title", "actions"} for a in listed)


def test_each_agent_has_one_conversation_and_new_replaces_it(db, settings):
    client = make_client(db, settings)
    first = open_conversation(client)
    assert first == {"id": first["id"], "agent": "profile", "messages": [], "level": "zero"}
    assert open_conversation(client)["id"] == first["id"]
    assert open_conversation(client, "sources")["id"] != first["id"]
    fresh = open_conversation(client, new=True)
    assert fresh["id"] != first["id"]
    assert client.get(f"{PREFIX}/agents/threads/{first['id']}").status_code == 404
    assert open_conversation(client)["id"] == fresh["id"]


def test_an_unknown_agent_or_conversation_is_not_found(db, settings):
    client = make_client(db, settings)
    assert client.post(f"{PREFIX}/agents/watch/thread", json={}).status_code == 404
    assert client.get(f"{PREFIX}/agents/threads/999").status_code == 404


def test_a_message_streams_and_reloading_shows_the_same_answer(db, settings):
    client = make_client(db, settings, [
        "Adding it.\n" + calls(("profile_add_avoid", {"text": "Robotics"})),
        "Here is more.\n" + proposal([{"label": "Imaging", "selected": True,
                                       "action": "profile_add_avoid", "args": {"text": "Imaging"}}])])
    tid = open_conversation(client)["id"]
    response = client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                           json={"content": "Leave out Robotics.", "attachment_ids": []})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = frames(response)
    assert [e["type"] for e in events if e["type"] != "delta"] == ["step", "proposal", "done"]
    thread = client.get(f"{PREFIX}/agents/threads/{tid}").json()
    user, answer = thread["messages"]
    assert user["role"] == "user" and user["content"] == "Leave out Robotics." and user["attachments"] == []
    assert answer["id"] == events[-1]["message_id"]
    assert answer["content"] == "".join(e["text"] for e in events if e["type"] == "delta").strip()
    assert answer["steps"] == [e["step"] for e in events if e["type"] == "step"]
    assert answer["proposal"] == next(e["proposal"] for e in events if e["type"] == "proposal")
    assert set(answer) == {"id", "role", "content", "attachments", "steps", "proposal", "error",
                           "created_at"}


def test_a_message_without_an_engine_answers_409(db, settings):
    client = make_client(db, settings)
    tid = open_conversation(client)["id"]
    response = client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                           json={"content": "Hello", "attachment_ids": []})
    assert response.status_code == 409 and response.json()["detail"] == NO_ENGINE_DETAIL


def test_an_empty_message_or_an_unknown_conversation_is_refused(db, settings):
    client = make_client(db, settings, ["x"])
    tid = open_conversation(client)["id"]
    assert client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                       json={"content": "  ", "attachment_ids": []}).status_code == 422
    assert client.post(f"{PREFIX}/agents/threads/999/messages",
                       json={"content": "Hi", "attachment_ids": []}).status_code == 404


def test_a_file_is_attached_and_sent_with_a_message(db, settings):
    client = make_client(db, settings, ["I see notes.txt."])
    tid = open_conversation(client)["id"]
    response = client.post(f"{PREFIX}/agents/threads/{tid}/attachments",
                           files={"file": ("notes.txt", b"Some notes.", "text/plain")})
    assert response.status_code == 200
    attached = response.json()
    assert set(attached) == {"id", "filename", "size"} and attached["filename"] == "notes.txt"
    sent = client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                       json={"content": "Read it.", "attachment_ids": [attached["id"]]})
    assert frames(sent)[-1]["type"] == "done"
    user = client.get(f"{PREFIX}/agents/threads/{tid}").json()["messages"][0]
    assert user["attachments"] == [attached]


def test_a_refused_file_answers_413_or_422_with_its_sentence(db, settings, monkeypatch):
    client = make_client(db, settings)
    tid = open_conversation(client)["id"]
    wrong = client.post(f"{PREFIX}/agents/threads/{tid}/attachments",
                        files={"file": ("photo.png", b"\x89PNG....", "image/png")})
    assert wrong.status_code == 422 and "PDF and plain text" in wrong.json()["detail"]
    monkeypatch.setattr(attachments, "MAX_BYTES", 10)
    big = client.post(f"{PREFIX}/agents/threads/{tid}/attachments",
                      files={"file": ("big.txt", b"x" * 50, "text/plain")})
    assert big.status_code == 413 and "larger than" in big.json()["detail"]


def test_a_file_of_another_conversation_cannot_be_sent(db, settings):
    client = make_client(db, settings, ["x"])
    profile = open_conversation(client)["id"]
    sources = open_conversation(client, "sources")["id"]
    other = client.post(f"{PREFIX}/agents/threads/{sources}/attachments",
                        files={"file": ("a.txt", b"Text.", "text/plain")}).json()
    response = client.post(f"{PREFIX}/agents/threads/{profile}/messages",
                           json={"content": "Read it.", "attachment_ids": [other["id"]]})
    assert response.status_code == 422 and "not attached" in response.json()["detail"]


def test_replacing_a_conversation_removes_its_files(db, settings):
    client = make_client(db, settings)
    tid = open_conversation(client)["id"]
    client.post(f"{PREFIX}/agents/threads/{tid}/attachments",
                files={"file": ("a.txt", b"Text.", "text/plain")})
    folder = settings.data_dir / attachments.FOLDER / str(tid)
    assert folder.is_dir()
    open_conversation(client, new=True)
    assert not folder.exists()


def test_apply_writes_once_and_a_second_call_returns_the_first_result(db, settings):
    client = make_client(db, settings, [proposal([
        {"label": "Robotics", "selected": True, "action": "profile_add_avoid",
         "args": {"text": "Robotics"}}])])
    tid = open_conversation(client)["id"]
    events = frames(client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                                json={"content": "Suggest.", "attachment_ids": []}))
    pid = next(e["proposal"]["id"] for e in events if e["type"] == "proposal")
    first = client.post(f"{PREFIX}/agents/proposals/{pid}/apply", json={"selected": [0]})
    assert first.status_code == 200
    body = first.json()
    assert body["applied"] is True and body["steps"][0]["ok"] and body["message"]
    again = client.post(f"{PREFIX}/agents/proposals/{pid}/apply", json={"selected": []})
    assert again.json() == body
    shown = client.get(f"{PREFIX}/agents/threads/{tid}").json()["messages"][-1]["proposal"]
    assert shown["applied"] and shown["applied_steps"] == body["steps"]


def test_apply_takes_a_changed_value_and_a_row_of_the_readers_own(db, settings):
    client = make_client(db, settings, [block({"proposal": {"intro": "Choose.", "button": "Apply", "groups": [
        {"label": "About you", "items": [{"label": "x", "selected": True, "action": "profile_set_statement",
                                         "args": {"statement": "I build batteries."}}]},
        {"label": "Leave out", "items": [{"label": "x", "selected": True, "action": "profile_add_avoid",
                                         "args": {"text": "Robotics"}}]}]}})])
    tid = open_conversation(client)["id"]
    events = frames(client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                                json={"content": "Suggest.", "attachment_ids": []}))
    pid = next(e["proposal"]["id"] for e in events if e["type"] == "proposal")
    url = f"{PREFIX}/agents/proposals/{pid}/apply"
    # A change for an index that is not a whole number, or a row for a group that takes none, is refused.
    assert client.post(url, json={"selected": [0], "edits": {"first": {"statement": "x"}}}).status_code == 422
    assert client.post(url, json={"selected": [0], "added": [{"group": 0, "values": {"text": "x"}}]}).status_code == 422
    done = client.post(url, json={"selected": [0, 1], "edits": {"0": {"statement": "I design cells."}},
                                  "added": [{"group": 1, "values": {"text": "Sports results"}}]})
    assert done.status_code == 200 and [s["ok"] for s in done.json()["steps"]] == [True, True, True]
    with Session(db) as session:
        stored = get_profile(session)
    assert stored["statement"] == "I design cells." and stored["avoid"] == ["Robotics", "Sports results"]


def test_a_choice_that_is_too_large_or_keyed_by_a_huge_index_is_refused_before_any_work(db, settings):
    client = make_client(db, settings, [proposal([
        {"label": "x", "selected": True, "action": "profile_add_avoid", "args": {"text": "Robotics"}}])])
    tid = open_conversation(client)["id"]
    events = frames(client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                                json={"content": "Suggest.", "attachment_ids": []}))
    url = f"{PREFIX}/agents/proposals/{next(e['proposal']['id'] for e in events if e['type'] == 'proposal')}/apply"
    assert client.post(url, json={"selected": [0], "edits": {"9" * 5000: {"text": "x"}}}).status_code == 422
    huge = client.post(url, json={"selected": [0], "edits": {"0": {"text": "x" * 200_000}}})
    assert huge.status_code == 413
    with Session(db) as session:
        assert (get_profile(session) or {}).get("avoid", []) == []


def test_an_outside_program_gets_a_page_instruction_with_the_shared_rules_in_place():
    from spyglass_service.radar.agents.definitions import CONVERSATION_PLACE
    from spyglass_service.radar.mcp_actions import guide_answer

    for job in ("page:profile", "page:sources", "page:settings"):
        text = guide_answer(job)["instructions"]
        assert CONVERSATION_PLACE not in text and "## How you talk with the reader" in text


def test_apply_of_an_unknown_proposal_or_index_is_refused(db, settings):
    client = make_client(db, settings, [proposal([
        {"label": "Robotics", "selected": True, "action": "profile_add_avoid",
         "args": {"text": "Robotics"}}])])
    assert client.post(f"{PREFIX}/agents/proposals/999/apply",
                       json={"selected": []}).status_code == 404
    tid = open_conversation(client)["id"]
    events = frames(client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                                json={"content": "Suggest.", "attachment_ids": []}))
    pid = next(e["proposal"]["id"] for e in events if e["type"] == "proposal")
    assert client.post(f"{PREFIX}/agents/proposals/{pid}/apply",
                       json={"selected": [3]}).status_code == 422


@pytest.mark.parametrize("method,path,kwargs", [
    ("post", "/agents/profile/thread", {"json": {}}),
    ("post", "/agents/threads/{tid}/messages", {"json": {"content": "Hi", "attachment_ids": []}}),
    ("post", "/agents/threads/{tid}/attachments", {"files": {"file": ("a.txt", b"x", "text/plain")}}),
    ("post", "/agents/proposals/1/apply", {"json": {"selected": []}}),
    ("get", "/agents/threads/{tid}", {}),
])
def test_requests_started_by_another_site_are_refused(db, settings, method, path, kwargs):
    client = make_client(db, settings, ["x"])
    tid = open_conversation(client)["id"]
    response = getattr(client, method)(PREFIX + path.format(tid=tid), headers=CROSS_SITE, **kwargs)
    assert response.status_code == 403


@pytest.mark.parametrize("method,path,kwargs", [
    ("get", "/agents", {}),
    ("post", "/agents/profile/thread", {"json": {}}),
    ("post", "/agents/threads/{tid}/messages", {"json": {"content": "Hi", "attachment_ids": []}}),
    ("post", "/agents/threads/{tid}/attachments", {"files": {"file": ("a.txt", b"x", "text/plain")}}),
    ("post", "/agents/proposals/1/apply", {"json": {"selected": []}}),
    ("get", "/agents/threads/{tid}", {}),
])
def test_a_page_on_another_port_of_this_computer_is_refused(db, settings, method, path, kwargs):
    # A browser marks a request from a page on another local port "same-site": same host, other port.
    client = make_client(db, settings, ["x"])
    tid = open_conversation(client)["id"]
    response = getattr(client, method)(PREFIX + path.format(tid=tid), headers=ANOTHER_PORT, **kwargs)
    assert response.status_code == 403


def test_another_local_page_cannot_write_through_a_proposal_or_read_a_conversation(db, settings):
    client = make_client(db, settings, [proposal([{
        "label": "Imaging", "selected": True, "action": "profile_add_avoid", "args": {"text": "Imaging"}}])])
    tid = open_conversation(client)["id"]
    events = frames(client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                                json={"content": "Suggest.", "attachment_ids": []}))
    pid = next(e["proposal"]["id"] for e in events if e["type"] == "proposal")
    planted = {"selected": [0], "added": [{"group": 0, "values": {"text": "Planted by another page"}}]}
    assert client.post(f"{PREFIX}/agents/proposals/{pid}/apply", json=planted,
                       headers=ANOTHER_PORT).status_code == 403
    with Session(db) as session:
        assert (get_profile(session) or {}).get("avoid", []) == []
    assert client.get(f"{PREFIX}/agents/threads/{tid}", headers=ANOTHER_PORT).status_code == 403
    # The Spyglass page itself, which a browser marks "same-origin", still applies it.
    own = client.post(f"{PREFIX}/agents/proposals/{pid}/apply", json={"selected": [0]},
                      headers={"Sec-Fetch-Site": "same-origin"})
    assert own.status_code == 200 and own.json()["applied"] is True


@pytest.mark.parametrize("path", ["/agents/profile/thread", "/agents/threads/{tid}/messages",
                                  "/agents/proposals/1/apply"])
def test_a_body_not_declared_as_json_is_refused(db, settings, path):
    client = make_client(db, settings, ["x"])
    tid = open_conversation(client)["id"]
    response = client.post(PREFIX + path.format(tid=tid), content=b'{"new": true}',
                           headers={"Content-Type": "text/plain"})
    assert response.status_code == 415


def test_agent_conversations_stay_apart_from_the_feed_conversation(db, settings):
    client = make_client(db, settings)
    tid = open_conversation(client)["id"]
    feed = threads.create_or_get_thread(db)
    assert feed["id"] != tid
    assert client.get(f"{PREFIX}/threads/{tid}").status_code == 404
    assert client.post(f"{PREFIX}/threads/{tid}/messages",
                       json={"content": "Hi"}).status_code == 404
    assert client.get(f"{PREFIX}/agents/threads/{feed['id']}").status_code == 404


def test_the_router_is_mounted_in_the_radar_api():
    from spyglass_service.radar.api import build_router

    paths = {route.path for route in build_router().routes}
    assert "/api/radar/agents" in paths
    assert "/api/radar/agents/proposals/{proposal_id}/apply" in paths


def test_a_newer_proposal_closes_the_earlier_one(db, settings):
    def item(text: str) -> dict:
        return {"label": text, "selected": True, "action": "profile_add_avoid", "args": {"text": text}}

    client = make_client(db, settings, [proposal([item("Robotics")]),
                                        proposal([item("Robotics"), item("Sports results")])])
    tid = open_conversation(client)["id"]
    ids = []
    for words in ("Suggest.", "Add sports too."):
        events = frames(client.post(f"{PREFIX}/agents/threads/{tid}/messages",
                                    json={"content": words, "attachment_ids": []}))
        ids.append(next(e["proposal"]["id"] for e in events if e["type"] == "proposal"))
    # The earlier proposal can no longer be applied, so the two are never both written.
    old = client.post(f"{PREFIX}/agents/proposals/{ids[0]}/apply", json={"selected": [0]})
    assert old.status_code == 422 and "newer proposal" in old.json()["detail"]
    with Session(db) as session:
        assert get_profile(session) is None
    new = client.post(f"{PREFIX}/agents/proposals/{ids[1]}/apply", json={"selected": [0, 1]})
    assert new.status_code == 200 and [s["ok"] for s in new.json()["steps"]] == [True, True]
    with Session(db) as session:
        assert get_profile(session)["avoid"] == ["Robotics", "Sports results"]
