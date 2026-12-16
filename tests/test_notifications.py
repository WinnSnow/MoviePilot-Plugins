import pytest
import requests
from app.plugins.wecomipguard.models import Config, NetworkError, ProtocolError
from app.plugins.wecomipguard.pushplus import SEND, Notifications, PushPlus, resolve_token
from app.plugins.wecomipguard.wecom import QR, QR_PATH

PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)
IMAGE = QR("key", QR_PATH + "?qrcode_key=key&login_type=login_admin", PNG)


class Reply:
    def __init__(self, raw=PNG, code=200):
        self.raw = raw
        self.status_code = 200
        self.code = code

    def iter_content(self, size):
        yield self.raw

    def json(self):
        return {"code": self.code}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def test_personal_token_priority():
    config = Config(push_token="personal")
    assert resolve_token(config, lambda x: {"token": "existing", "topic": "ignored"}) == "existing"
    assert resolve_token(config, lambda x: None) == "personal"
    assert (
        resolve_token(Config(push_token="personal", push_reuse=False), lambda x: {"token": "t"})
        == "personal"
    )


@pytest.mark.parametrize("raw,template", [(PNG, "html"), (b"<html>", "txt"), (PNG + b"diff", "txt")])
def test_pushplus_images_and_fallback(monkeypatch, raw, template):
    sent = []

    def get(session, url, **kwargs):
        assert url == IMAGE.url and not session.cookies
        assert not kwargs["allow_redirects"]
        return Reply(raw)

    def post(session, url, **kwargs):
        assert url == SEND and not kwargs["allow_redirects"]
        sent.append(kwargs["json"])
        return Reply()

    monkeypatch.setattr(requests.Session, "get", get)
    monkeypatch.setattr(requests.Session, "post", post)
    push = PushPlus("self", clock=lambda: 300)
    push.send("测试", "<text>", IMAGE, 420)
    (payload,) = sent
    assert "topic" not in payload and payload["timestamp"] == "420000"
    assert payload["template"] == template
    if template == "html":
        assert "&lt;text&gt;" in payload["content"] and '<img src="https://' in payload["content"]
    else:
        assert "二维码" not in payload["content"] and "图片外链校验失败" in payload["content"]
    with pytest.raises(ProtocolError):
        push.send("测试", "已经超时", IMAGE, 290)
    assert len(sent) == 1


def test_image_rejected_resends_text_once(monkeypatch):
    sent = []

    def post(session, url, **kwargs):
        sent.append(kwargs["json"]["template"])
        return Reply(code=500 if len(sent) == 1 else 200)

    monkeypatch.setattr(requests.Session, "post", post)
    monkeypatch.setattr(PushPlus, "_public", lambda self, *args: True)
    result = PushPlus("token", clock=lambda: 1).send("测试", "图片", IMAGE, 20)
    assert result == "文字" and sent == ["html", "txt"]


def test_no_unrelated_image_url_and_expired_deadline():
    push = PushPlus("token")
    assert not push._public(QR("abc", "http://localhost/test", PNG), 1)
    assert not push._public(QR("abc", "https://work.weixin.qq.com.other/test", PNG), 1)


def test_fallback_and_dedup(rig):
    class Offline:
        def send(self, *args):
            raise NetworkError("test-only")

    inbox = []
    n = Notifications(rig.config, rig.store, Offline(), lambda *a: inbox.append(a), lambda *a: None)
    for _ in range(20):
        n.notify("expired", "需要登录", "text", incident="expired")
    assert len(inbox) == 1
    rig.store.recovered("expired")
    n.notify("expired", "需要登录", "text", incident="expired")
    assert len(inbox) == 2
    n.notify("unchanged", "IP 未变", "text")
    assert len(inbox) == 2


def test_failure_and_recovery_reset(rig):
    rig.local()
    g = rig.build()
    for app in rig.peer.lists:
        rig.peer.lists[app] = ProtocolError("failed")
    g.login.check(startup=True)
    for _ in range(3):
        g._update()
    assert sum("同步异常" in msg[0] for msg in rig.logs.push) == 1
    for app in rig.peer.lists:
        rig.peer.lists[app] = []
    g._update()
    assert len(rig.logs.push) == 3 and "更新成功" in rig.logs.push[-1][0]
    assert "8.8.8.8" not in str(rig.logs.push)
    assert "8.***.***.8" in str(rig.logs.push)
