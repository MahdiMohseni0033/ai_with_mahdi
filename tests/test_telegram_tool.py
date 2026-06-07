from src.tools.telegram_tool import TelegramTool, escape_html


class FakeResponse:
    ok = True
    status_code = 200

    def json(self):
        return {"ok": True, "result": {"message_id": 42}}


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, json=None, data=None, files=None, timeout=None):
        self.calls.append((url, json, data, files, timeout))
        return FakeResponse()


def test_escape_html_escapes_model_content():
    assert escape_html('A <model> & "notes"') == 'A &lt;model&gt; &amp; "notes"'


def test_send_message_uses_bot_api_html_mode():
    session = FakeSession()
    tool = TelegramTool("secret-token", session=session)

    result = tool.send_message("@test_channel", "<b>Test</b>")

    assert result.message_id == 42
    url, payload, _data, _files, timeout = session.calls[0]
    assert url.endswith("/botsecret-token/sendMessage")
    assert payload["chat_id"] == "@test_channel"
    assert payload["parse_mode"] == "HTML"
    assert timeout == 30


def test_send_photo_uses_bot_api_photo_mode(tmp_path):
    session = FakeSession()
    image = tmp_path / "photo.jpg"
    image.write_bytes(b"image")

    result = TelegramTool("secret-token", session=session).send_photo(
        "@test_channel", image, "<b>Caption</b>"
    )

    assert result.message_id == 42
    url, _json, data, files, _timeout = session.calls[0]
    assert url.endswith("/botsecret-token/sendPhoto")
    assert data["chat_id"] == "@test_channel"
    assert data["parse_mode"] == "HTML"
    assert files["photo"][0] == "photo.jpg"


def test_delete_message_uses_bot_api_delete():
    session = FakeSession()

    TelegramTool("secret-token", session=session).delete_message("@test_channel", 7)

    url, payload, _data, _files, _timeout = session.calls[0]
    assert url.endswith("/botsecret-token/deleteMessage")
    assert payload == {"chat_id": "@test_channel", "message_id": 7}
