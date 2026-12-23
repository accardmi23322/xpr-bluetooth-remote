# SPDX-License-Identifier: GPL-3.0-or-later
"""A stand-in for the radio on a socket pair. Everything in it is invented, the login key included."""
from contextlib import contextmanager
import socket
import struct
import threading

from xpr_remote import protocol as x
from xpr_remote.radio import Radio

KEY = (0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555)
CHALLENGE = bytes(range(1, 9))


def screen(line, text):
    raw = ("\x1b[1;1H" + text).encode("utf-16-be")
    return b"\xb4\x01" + bytes([line, 1]) + struct.pack("!H", len(raw)) + raw


def call(kind, radio_id=1234567, talkgroup=9):
    return b"\xb4\x1e\x06" + bytes([kind, 1, 3]) + radio_id.to_bytes(3, "big") + b"\0\0\3" + talkgroup.to_bytes(3, "big")


class FakeRadio(threading.Thread):
    """zones: channels in each zone. direct: whether function 05 works. lose: which requests (from 1) are not answered."""

    def __init__(self, link, zones=(3, 5), direct=True, lose=(), says=(), key=KEY):
        super().__init__(daemon=True)
        self.link, self.zones, self.direct, self.lose, self.says, self.key = link, zones, direct, set(lose), list(says), key
        self.zone, self.channel, self.functions, self.requests, self.acks, self.problem = 1, 2, [], 0, 0, None

    def send(self, opcode, payload=b"", **more):
        self.link.sendall(x.encode_frame(opcode, source=6, payload=payload, **more))

    def say(self, payload):
        self.send(x.DATA, payload, protocol=x.XCMP, destination=0x102, transaction=900)

    def run(self):
        try:
            self.talk()
        except (x.ConnectionLost, OSError):
            pass
        except Exception as exc:                                    # noqa: BLE001 - shown by the test
            self.problem = exc
        finally:
            self.link.close()

    def talk(self):
        self.send(x.MASTER_STATUS, bytes(7))
        assert x.read_frame(self.link, 5).opcode == x.AUTH_REQUEST
        self.send(x.AUTH_REPLY, b"\xff\xfe" + CHALLENGE)
        login = x.read_frame(self.link, 5)
        if login.payload[4:] != x.login_response(CHALLENGE, self.key):
            return
        self.send(x.CONNECT_REPLY, bytes.fromhex("010001020a01") + bytes(8))
        for payload in self.says:
            self.say(payload)
        while True:
            frame = x.read_frame(self.link, 30)
            if frame.opcode == x.DATA_ACK:
                self.acks += 1
                continue
            self.requests += 1
            answer = self.answer(frame.xcmp, frame.payload[2:])
            if self.requests not in self.lose:
                self.send(x.DATA, struct.pack("!H", frame.xcmp | 0x8000) + answer, protocol=x.XCMP, destination=0x102,
                          transaction=frame.transaction)

    def answer(self, opcode, args):
        if opcode == x.VERSION:
            return b"\0R00.00.01\0"
        if opcode == x.RADIO_STATUS:
            return b"\0" + {x.MODEL: b"\x07TESTMODEL", x.SERIAL: b"\x08TEST0001", x.RSSI: b"\x02\x5a\x80", x.LOW_BATTERY: b"\x04\0"}[args[0]]
        assert opcode == x.CHANNEL and len(args) == 5
        function, before = args[0], (self.zone, self.channel)
        if function != x.WHERE:
            self.functions.append(function)
        if function == x.GO_TO:
            zone, channel = struct.unpack("!HH", args[1:])
            if not self.direct or not 1 <= zone <= len(self.zones) or not 1 <= channel <= self.zones[zone - 1]:
                return b"\x04"
            self.zone, self.channel = zone, channel
        elif function in (x.ZONE_UP, x.ZONE_DOWN):
            self.zone, self.channel = min(len(self.zones), max(1, self.zone + (1 if function == x.ZONE_UP else -1))), 1
        elif function in (x.CHANNEL_UP, x.CHANNEL_DOWN):          # past the last channel comes the first again
            self.channel = (self.channel - 1 + (1 if function == x.CHANNEL_UP else -1)) % self.zones[self.zone - 1] + 1
        if (self.zone, self.channel) != before:
            self.say(b"\xb4\x0d" + struct.pack("!HH", self.zone, self.channel))
        return bytes([0, function]) + struct.pack("!HH", self.zone, self.channel)


@contextmanager
def connected(on_event=None, key=KEY, **how):
    """(Radio, FakeRadio), logged in."""
    ours, theirs = socket.socketpair()
    fake = FakeRadio(theirs, **how)
    fake.start()
    try:
        yield Radio(ours, key, on_event), fake
    finally:
        ours.close()
        fake.join(5)
        assert fake.problem is None, repr(fake.problem)
