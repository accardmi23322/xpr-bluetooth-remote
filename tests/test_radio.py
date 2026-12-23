# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from fake_radio import KEY, call, connected, screen
from xpr_remote import ConnectionLost, Declined, NoAnswer, NotAllowed
from xpr_remote import protocol as x


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """Lost answers are given up on after a moment, so the tests don't wait."""
    real = x.Connection.request
    monkeypatch.setattr(x.Connection, "request", lambda self, opcode, arguments, seconds=0.3: real(self, opcode, arguments, seconds))


def test_login_and_state():
    with connected() as (radio, _):
        state = radio.refresh()
        assert (state.model, state.serial, state.firmware) == ("TESTMODEL", "TEST0001", "R00.00.01")
        assert (state.zone, state.channel, state.rssi, state.low_battery) == (1, 2, -90.5, False)


def test_a_wrong_key_says_so():
    with pytest.raises(Declined, match="login key"):
        with connected(key=(1, 2, 3, 4, 5)):
            pass


def test_what_the_radio_says_is_understood_and_acknowledged():
    heard = []
    with connected(heard.append, says=[screen(3, "TEST CHANNEL"), call(1), b"\xb4\x06\0\0\x07\0", b"\xb4\x57\1\2"]) as (radio, fake):
        radio.listen(0.3)
        assert radio.state.screen == {3: "TEST CHANNEL"} and radio.state.volume == 7
        assert radio.state.call == {"radio_id": 1234567, "talkgroup": 9} and radio.in_call()
        assert heard[-1] == {"what": None, "xcmp": "B457", "payload": "0102"}
        with pytest.raises(Declined, match="in a call"):
            radio.step("channel_up")
        assert fake.functions == []
        fake.say(call(3))
        radio.listen(0.3)
        assert radio.state.call is None
        assert radio.step("channel_up") == (1, 3)
    assert fake.acks >= 5


def test_steps():
    with connected() as (radio, fake):
        assert [radio.step(s) for s in ("channel_up", "channel_down", "zone_up", "zone_down")] == [(1, 3), (1, 2), (2, 1), (1, 1)]
        assert fake.functions == [3, 4, 1, 2]
        with pytest.raises(Declined, match="stayed on zone 1"):
            radio.step("zone_down")
        with pytest.raises(ValueError):
            radio.step("transmit")


def test_go_to_directly():
    with connected() as (radio, fake):
        assert radio.go_to(2, 5) == (2, 5)
        assert fake.functions == [x.GO_TO]
        assert radio.go_to(2, 5) == (2, 5) and len(fake.functions) == 1        # already there: nothing is sent


def test_go_to_by_steps_when_the_direct_way_is_declined():
    with connected(direct=False) as (radio, fake):
        assert radio.go_to(2, 3) == (2, 3)
        assert fake.functions == [5, 1, 3, 3]


@pytest.mark.parametrize("place", [(3, 1), (1, 4), (2, 6)])
def test_go_to_a_place_that_is_not_there(place):
    with connected() as (radio, _):
        with pytest.raises(Declined, match="has no zone"):
            radio.go_to(*place)


def test_a_change_whose_answer_is_lost_is_not_sent_again():
    with connected(lose={5}) as (radio, fake):                                 # 3 questions at login, where, the step
        assert radio.step("channel_up") == (1, 3)
        assert fake.functions == [x.CHANNEL_UP]


def test_late_answers():
    with connected(lose={4, 5}) as (radio, _):
        assert radio.where() == (1, 2)
    with connected(lose=range(4, 13)) as (radio, _):
        radio.refresh()
        radio.refresh()
        with pytest.raises(ConnectionLost):
            radio.refresh()


def test_nothing_else_can_be_sent():
    with connected() as (radio, fake):
        before = fake.requests
        for opcode, first in ((0x040D, 6), (0x040D, 7), (0x000E, 0x01), (0x0109, 0), (0x0415, 0)):
            with pytest.raises(NotAllowed):
                radio.connection.request(opcode, bytes([first, 0]))
        radio.where()
        assert fake.requests == before + 1


def test_a_closed_connection():
    with connected() as (radio, fake):
        fake.link.shutdown(2)
        with pytest.raises(ConnectionLost):
            radio.where()
    assert not issubclass(NoAnswer, ConnectionLost) and len(KEY) == 5
