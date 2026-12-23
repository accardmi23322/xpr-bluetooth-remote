# SPDX-License-Identifier: GPL-3.0-or-later
"""The key file, the command line, the web page and the Bluetooth commands."""
from contextlib import contextmanager
import http.client
import json
import stat
import threading
import time

import pytest

import fake_radio
from xpr_remote import bluetooth, cli, loginkey, messages, web
from xpr_remote.protocol import RadioError


@pytest.fixture(autouse=True)
def own_key_file(monkeypatch, tmp_path):
    monkeypatch.setenv("XPR_REMOTE_KEY_FILE", str(tmp_path / "x" / "login.key"))
    monkeypatch.delenv("XPR_REMOTE_RADIO", raising=False)
    monkeypatch.setattr(bluetooth, "stop_on_sigterm", lambda: None)


def test_key_file():
    with pytest.raises(loginkey.KeyMissing, match="set-key"):
        loginkey.load()
    file = loginkey.save("0x11111111, 22222222 33333333\n44444444 55555555  # mine")
    assert loginkey.load() == fake_radio.KEY and stat.S_IMODE(file.stat().st_mode) == 0o600
    for bad in ("", "11111111 22222222", "1 2 3 4 5", "GGGGGGGG 22222222 33333333 44444444 55555555"):
        with pytest.raises(loginkey.KeyMissing):
            loginkey.save(bad)
    assert loginkey.load() == fake_radio.KEY


def test_unknown_and_short_messages():
    assert messages.decode(0xB457, b"\1\2") is None
    for code in messages.NAMES:
        for size in range(9):
            messages.decode(code, bytes(size))


@contextmanager
def opened(address, on_event=None, **options):
    with fake_radio.connected(on_event) as (radio, _):
        yield radio


def test_command_line(monkeypatch, capsys):
    monkeypatch.setattr(bluetooth, "open_radio", opened)

    def run(*args):
        code = cli.main(["-r", "00:00:5E:00:53:01", *args])
        said = capsys.readouterr()
        return code, said.out + said.err
    assert run("go", "2", "4") == (0, "Zone 2, channel 4\n")
    assert run("channel-up") == (0, "Zone 1, channel 3\n")
    code, out = run("status", "--json")
    assert code == 0 and json.loads(out)["channel"] == 2
    assert "TESTMODEL" in run("status")[1]
    code, out = run("go", "9", "1")
    assert code == 1 and "has no zone 9" in out
    assert cli.main(["status"]) == 1 and "Which radio?" in capsys.readouterr().err


@contextmanager
def page(control):
    worker = web.Worker(lambda: opened(None))
    server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.handler(worker, control, {"radio.test"}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    worker.start()

    def ask(path, body=None, host="radio.test", **headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        c.request("GET" if body is None else "POST", path, body, {"Host": host, **headers})
        r = c.getresponse()
        return r.status, r.read()
    end = time.monotonic() + 5
    while not worker.view["connected"] and time.monotonic() < end:
        time.sleep(0.05)
    try:
        yield ask
    finally:
        worker.ending.set()
        server.shutdown()
        server.server_close()
        worker.join(10)


def test_web_page():
    own = {"X-Requested-With": "xpr-remote"}
    with page(control=True) as ask:
        assert ask("/")[0] == 200 and ask("/nothing")[0] == 404
        assert json.loads(ask("/api/state")[1])["radio"]["channel"] == 2
        assert json.loads(ask("/api/change", '{"move":"go","zone":2,"channel":4}', **own)[1]) == {"ok": True, "message": "Zone 2, channel 4"}
        for bad in ('{"move":"write"}', "[]", "x", '{"move":"go","zone":"2","channel":1}'):
            assert json.loads(ask("/api/change", bad, **own)[1])["ok"] is False
        assert ask("/api/change", '{"move":"channel_up"}')[0] == 400                    # another site's form
        assert ask("/api/state", host="evil.example")[0] == 403                          # another name for this computer
        assert json.loads(ask("/api/state")[1])["connected"]
    with page(control=False) as ask:
        assert ask("/api/change", '{"move":"channel_up"}', **own)[0] == 403


ADDRESS = "00:00:5E:00:53:01"


def test_bluetooth_commands(monkeypatch):
    ran, answers = [], {"Paired": "b true", "Connected": "b false", "show": "[]", "Connect": 's "bnep0"'}

    def run(*args, root=False, timeout=30):
        ran.append((args, root))
        return next((v for k, v in answers.items() if k in args), "")
    monkeypatch.setattr(bluetooth, "_run", run)
    with pytest.raises(KeyError):
        with bluetooth.link(ADDRESS):
            raise KeyError                                       # it is closed again whatever happens
    changes = [a for a, root in ran if root]
    assert [a[-3:] if a[0] == "busctl" else a[1:3] for a in changes] == [
        ("Connect", "s", "nap"), ("link", "set"), ("address", "add"), ("route", "add"),
        ("/org/bluez/hci0/dev_00_00_5E_00_53_01", "org.bluez.Network1", "Disconnect")]
    ran.clear()
    answers["Connected"] = "b true"                              # opened by something else: used, and left open
    with bluetooth.link(ADDRESS):
        pass
    assert not [a for a, root in ran if root]
    answers["Paired"] = "b false"
    with pytest.raises(bluetooth.LinkError, match="not paired"):
        with bluetooth.link(ADDRESS):
            pass
    with pytest.raises(RadioError, match="not a Bluetooth address"):
        with bluetooth.link("hello; reboot"):
            pass
