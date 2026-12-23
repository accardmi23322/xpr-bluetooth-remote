# SPDX-License-Identifier: GPL-3.0-or-later
# The XNL handshake and login cipher are adapted from Redline Labs Digital Dash (GPL-3.0-or-later):
# https://github.com/redline-labs/digital_dashboard. See CREDITS.md.
"""XNL framing and login, and the few XCMP requests this project may send. See docs/PROTOCOL.md."""
from dataclasses import dataclass
import select
import struct
import time

HEADER = struct.Struct("!HHBBHHHH")
MAX_FRAME = 4096

# XNL opcodes
MASTER_STATUS, AUTH_REQUEST, AUTH_REPLY, CONNECT_REQUEST, CONNECT_REPLY = 2, 4, 5, 6, 7
DATA, DATA_ACK = 11, 12
XCMP = 1                                   # the XNL protocol number of XCMP messages

# XCMP opcodes
RADIO_STATUS, VERSION, CHANNEL = 0x000E, 0x000F, 0x040D

# Radio status items. Others exist, but asking for unknown ones is said to restart some radios.
RSSI, LOW_BATTERY, MODEL, SERIAL = 0x02, 0x04, 0x07, 0x08

# Channel functions
ZONE_UP, ZONE_DOWN, CHANNEL_UP, CHANNEL_DOWN, GO_TO, WHERE = 1, 2, 3, 4, 5, 0x80

# Everything that may ever be sent as a request: (opcode, first argument). Connection.request refuses the rest, so
# nothing built on this library can program the radio or key its transmitter by mistake.
ALLOWED = frozenset({(VERSION, 0), *((RADIO_STATUS, i) for i in (RSSI, LOW_BATTERY, MODEL, SERIAL)),
                     *((CHANNEL, f) for f in (ZONE_UP, ZONE_DOWN, CHANNEL_UP, CHANNEL_DOWN, GO_TO, WHERE))})


class RadioError(Exception):
    """Something went wrong with the radio."""


class NoAnswer(RadioError):
    """The radio did not answer in time. The connection itself may be fine."""


class Declined(RadioError):
    """The radio answered, and said no (or something unexpected)."""


class ConnectionLost(RadioError):
    """The connection closed or carries something that is not XNL."""


class NotAllowed(RadioError):
    """The request is not one this library sends."""


@dataclass(frozen=True)
class Frame:
    opcode: int
    protocol: int
    flags: int
    destination: int
    source: int
    transaction: int
    payload: bytes

    @property
    def xcmp(self):
        """The XCMP opcode, or None when this is not an XCMP message."""
        if self.opcode == DATA and self.protocol == XCMP and len(self.payload) >= 2:
            return int.from_bytes(self.payload[:2], "big")
        return None


def encode_frame(opcode, protocol=0, flags=0, destination=0, source=0, transaction=0, payload=b""):
    return HEADER.pack(12 + len(payload), opcode, protocol, flags, destination, source, transaction, len(payload)) + payload


def _read(link, size, deadline):
    data = bytearray()
    while len(data) < size:
        left = deadline - time.monotonic()
        if left <= 0:
            raise ConnectionLost("The radio stopped in the middle of a message.")
        link.settimeout(left)
        try:
            part = link.recv(size - len(data))
        except TimeoutError as exc:
            raise ConnectionLost("The radio stopped in the middle of a message.") from exc
        except OSError as exc:
            raise ConnectionLost("The connection to the radio was lost.") from exc
        if not part:
            raise ConnectionLost("The radio closed the connection.")
        data.extend(part)
    return bytes(data)


def read_frame(link, seconds):
    """The next whole message, or NoAnswer when none begins within that time. A message that has begun gets time to
    finish, so a late answer never leaves half a message behind."""
    try:
        ready = select.select([link], [], [], max(0.0, seconds))[0]
    except (OSError, ValueError) as exc:
        raise ConnectionLost("The connection to the radio was lost.") from exc
    if not ready:
        raise NoAnswer("The radio did not answer in time.")
    deadline = time.monotonic() + 5
    first = _read(link, 2, deadline)
    length = int.from_bytes(first, "big")
    if not 12 <= length <= MAX_FRAME - 2:
        raise ConnectionLost("Not an XNL message (bad length).")
    raw = first + _read(link, length, deadline)
    _, opcode, protocol, flags, destination, source, transaction, size = HEADER.unpack_from(raw)
    if size != len(raw) - HEADER.size:
        raise ConnectionLost("Not an XNL message (length mismatch).")
    return Frame(opcode, protocol, flags, destination, source, transaction, raw[HEADER.size:])


def login_response(challenge, key):
    """The answer to the radio's 8 byte login challenge. key: the five numbers of the login key (loginkey.py)."""
    if len(challenge) != 8:
        raise ConnectionLost("Unexpected login challenge.")
    delta, *k = key
    left, right = struct.unpack("!II", challenge)
    mask, total = 0xFFFFFFFF, 0
    for _ in range(32):
        total = (total + delta) & mask
        left = (left + (((right << 4) + k[0]) ^ (right + total) ^ ((right >> 5) + k[1]))) & mask
        right = (right + (((left << 4) + k[2]) ^ (left + total) ^ ((left >> 5) + k[3]))) & mask
    return struct.pack("!II", left, right)


class Connection:
    """One logged in XNL connection on an open socket.

    on_message is called with each XCMP message that is not the answer to a request: what the radio says by itself.
    """

    def __init__(self, link, key, on_message=lambda frame: None, acknowledge=True):
        self.key, self.link, self.on_message, self.acknowledge = key, link, on_message, acknowledge
        self.master = self.address = self.transaction = self.flags = 0

    def _send(self, opcode, **fields):
        self.link.settimeout(10)
        try:
            self.link.sendall(encode_frame(opcode, **fields))
        except OSError as exc:
            raise ConnectionLost("The connection to the radio was lost.") from exc

    def _wait(self, opcode, seconds=5):
        end = time.monotonic() + seconds
        while True:
            frame = read_frame(self.link, end - time.monotonic())
            if frame.opcode == opcode and frame.protocol == 0 and (not self.master or frame.source == self.master):
                return frame

    def login(self):
        master = self._wait(MASTER_STATUS)
        if not master.source:
            raise ConnectionLost("Unexpected greeting from the radio.")
        self.master = master.source
        self._send(AUTH_REQUEST, destination=self.master)
        auth = self._wait(AUTH_REPLY)
        if len(auth.payload) != 10:
            raise ConnectionLost("Unexpected login challenge.")
        self.transaction = 1
        self._send(CONNECT_REQUEST, flags=8, destination=self.master, source=int.from_bytes(auth.payload[:2], "big"),
                   transaction=1, payload=bytes([0, 0, 10, 0]) + login_response(auth.payload[2:], self.key))
        try:
            reply = self._wait(CONNECT_REPLY)
        except (NoAnswer, ConnectionLost):
            raise Declined("The radio did not accept the login. Check your login key (docs/LOGIN-KEY.md).") from None
        self.address = int.from_bytes(reply.payload[2:4], "big")
        if not self.address:
            raise Declined("The radio did not accept the login. Check your login key (docs/LOGIN-KEY.md).")

    def _received(self, frame):
        """Acknowledge a message to us, and pass it on when the radio sent it by itself."""
        if self.acknowledge and frame.opcode == DATA and frame.destination in (0, self.address):
            self._send(DATA_ACK, protocol=frame.protocol, flags=frame.flags, destination=frame.source,
                       source=self.address, transaction=frame.transaction)
        code = frame.xcmp
        if code is not None and code & 0xF000 != 0x8000:          # 8xxx: a late answer to a question we gave up on
            self.on_message(frame)

    def listen(self, seconds):
        """Take in one message, waiting at most that long. False when there was none."""
        try:
            frame = read_frame(self.link, seconds)
        except NoAnswer:
            return False
        self._received(frame)
        return True

    def request(self, opcode, arguments, seconds=4):
        """Send one XCMP request and return what follows the result code of its answer."""
        if not arguments or (opcode, arguments[0]) not in ALLOWED:
            raise NotAllowed("This library does not send that request.")
        if not self.address:
            raise ConnectionLost("Not logged in to the radio.")
        self.transaction = self.transaction % 65535 + 1
        self.flags = (self.flags + 1) & 7
        sent = self.transaction
        self._send(DATA, protocol=XCMP, flags=self.flags, destination=self.master, source=self.address,
                   transaction=sent, payload=struct.pack("!H", opcode) + bytes(arguments))
        end = time.monotonic() + seconds
        while True:
            frame = read_frame(self.link, end - time.monotonic())
            self._received(frame)
            if frame.xcmp == opcode | 0x8000 and frame.source == self.master and frame.transaction == sent:
                body = frame.payload[2:]
                if not body or body[0]:
                    raise Declined("The radio declined the request (result %s)." % (body[:1].hex().upper() or "none"))
                return body[1:]
