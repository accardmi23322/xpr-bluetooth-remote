# SPDX-License-Identifier: GPL-3.0-or-later
"""The radio: what it shows, and the four steps and one jump that change its channel."""
from dataclasses import asdict, dataclass, field
import struct
import time

from . import protocol as x
from .messages import CALL_RECEIVING, CALL_TRANSMITTING, decode

STEPS = {"channel_up": x.CHANNEL_UP, "channel_down": x.CHANNEL_DOWN, "zone_up": x.ZONE_UP, "zone_down": x.ZONE_DOWN}
CALL_LIMIT = 240            # seconds: a call whose end was never heard is over by then
MISSES = 3                  # unanswered checks in a row before the connection counts as lost
MOST_STEPS = 64


@dataclass
class State:
    """What is known about the radio. None: not known (yet)."""
    model: str = None
    serial: str = None
    firmware: str = None
    zone: int = None
    channel: int = None
    screen: dict = field(default_factory=dict)      # line number: text. The radio sends a line only when it changes
    call: dict = None                               # {"radio_id", "talkgroup"} while a call is on
    transmitting: bool = None                       # the push-to-talk is pressed
    rssi: float = None                              # dBm
    low_battery: bool = None
    volume: int = None
    backlight: bool = None

    def as_dict(self):
        return asdict(self)


class Radio:
    """A logged in radio on an open socket. Not safe for use by several threads at once.

    on_event, when given, is called with a dictionary for each thing the radio says by itself:
    {"what": "channel", "zone": 2, "channel": 5}, or {"what": None, "xcmp": "B457", "payload": "..."} when its
    meaning is not known.
    """

    def __init__(self, link, key, on_event=None, acknowledge=True):
        self.state, self.on_event = State(), on_event or (lambda event: None)
        self._call_at, self._missed = 0.0, 0
        self._receiving, self._keyed_at = False, 0.0
        self.connection = x.Connection(link, key, self._heard, acknowledge)
        self.connection.login()
        for name, opcode, item in (("model", x.RADIO_STATUS, x.MODEL), ("serial", x.RADIO_STATUS, x.SERIAL),
                                   ("firmware", x.VERSION, 0)):
            try:
                body = self.connection.request(opcode, bytes([item]))
            except (x.Declined, x.NoAnswer):
                continue
            body = body[1:] if opcode == x.RADIO_STATUS else body
            setattr(self.state, name, body.rstrip(b"\0").decode("ascii", errors="replace") or None)

    # ---- listening ----------------------------------------------------------------------------------------------
    def _heard(self, frame):
        body = frame.payload[2:]
        event = decode(frame.xcmp, body)
        if event is None:
            return self.on_event({"what": None, "xcmp": "%04X" % frame.xcmp, "payload": body.hex()})
        what, state = event["what"], self.state
        if what == "channel":
            state.zone, state.channel = event["zone"], event["channel"]
        elif what == "screen":
            state.screen[event["line"]] = event["text"]
        elif what == "call":
            state.call = {k: event[k] for k in ("radio_id", "talkgroup")} if event["active"] else None
            self._call_at = time.monotonic()
            if event["type"] == CALL_RECEIVING:
                self._receiving = True
            elif event["type"] == CALL_TRANSMITTING or not event["active"]:
                self._receiving = False
        elif what == "microphone":
            state.transmitting, self._keyed_at = event["on"], time.monotonic()
        elif what == "volume":
            state.volume = event["level"]
        elif what == "backlight":
            state.backlight = event["on"]
        self.on_event(event)

    def in_call(self):
        if self.state.call and time.monotonic() - self._call_at > CALL_LIMIT:
            self.state.call = None
        return self.state.call is not None

    def transmitting(self):
        """Whether the push-to-talk is pressed, as far as the radio told."""
        if self.state.transmitting and time.monotonic() - self._keyed_at > CALL_LIMIT:
            self.state.transmitting = None
        return bool(self.state.transmitting)

    def receiving(self):
        """Whether the call that is on is surely someone else's. A call that was already on when the connection was made is
        not sure: it could be our own."""
        return self.in_call() and self._receiving and not self.transmitting()

    def listen(self, seconds):
        """Take in what the radio says for that long. The state is kept up to date."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.connection.listen(left)
        self.in_call()

    # ---- asking -------------------------------------------------------------------------------------------------
    def where(self):
        """Ask for the zone and channel. Returns them as (zone, channel)."""
        for left in (2, 1, 0):                       # asking changes nothing, so a late answer is asked for again
            try:
                body = self.connection.request(x.CHANNEL, bytes([x.WHERE, 0, 0, 0, 0]))
                break
            except x.NoAnswer:
                if not left:
                    raise
        if len(body) != 5:
            raise x.Declined("Unexpected answer about the channel.")
        self.state.zone, self.state.channel = struct.unpack("!HH", body[1:])
        return self.state.zone, self.state.channel

    def refresh(self):
        """Ask for the channel, the signal strength and the battery. One late answer is forgiven, three in a row are not."""
        try:
            self.where()
            for name, item in (("rssi", x.RSSI), ("low_battery", x.LOW_BATTERY)):
                try:
                    body = self.connection.request(x.RADIO_STATUS, bytes([item]))
                except x.Declined:
                    continue
                if len(body) < 2 or body[0] != item:
                    continue
                if name == "rssi":                   # dBm below zero, then 1/256 steps
                    self.state.rssi = -round(body[1] + (body[2] / 256 if len(body) > 2 else 0), 1)
                else:
                    self.state.low_battery = bool(body[1])
            self._missed = 0
        except x.NoAnswer:
            self._missed += 1
            if self._missed >= MISSES:
                raise x.ConnectionLost("The radio no longer answers.") from None
        return self.state

    # ---- changing the channel ------------------------------------------------------------------------------------
    def _ready(self):
        before = self.where()                        # also takes in a call or a key press of a moment ago
        if why := self._busy():
            raise x.Declined(why + " Try again when it ends.")
        return before

    def _busy(self):
        """Why the channel must stay as it is, or None. Leaving a call that is only received is fine."""
        if self.transmitting():
            return "The radio is transmitting."
        if self.in_call() and not self.receiving():
            return "The radio is in a call that may be its own."
        return None

    def _change(self, function, arguments, before):
        """Send one change, then look where the radio is. A change whose answer is late may still have happened, so it is
        never sent again without looking first."""
        asked = time.monotonic()
        try:
            self.connection.request(x.CHANNEL, bytes([function]) + arguments)
        except x.NoAnswer:
            pass
        for wait in (0, 0.2, 0.4, 0.6):
            time.sleep(wait)
            now = self.where()
            if now != before:
                break
        if now != before and self._call_at < asked:  # the radio does not say that a call ended when we leave it
            self.state.call, self._receiving = None, False
        return now

    def step(self, name):
        """"channel_up", "channel_down", "zone_up" or "zone_down", as if the knob was turned. Returns (zone, channel)."""
        if name not in STEPS:
            raise ValueError("Unknown step: " + str(name))
        before = self._ready()
        after = self._change(STEPS[name], bytes(4), before)
        if after == before:
            raise x.Declined("The radio stayed on zone %d, channel %d." % after)
        return after

    def go_to(self, zone, channel):
        """Tune to a zone and channel by number. Tries the direct way, then single steps. Returns (zone, channel)."""
        for n in (zone, channel):
            if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 1000:
                raise ValueError("Zone and channel are numbers from 1.")
        target, here = (zone, channel), self._ready()
        if here == target:
            return here
        try:
            here = self._change(x.GO_TO, struct.pack("!HH", zone, channel), here)
        except x.Declined:                           # no such place, or a radio without the direct way
            here = self.where()
        steps = 0
        for i, kind in ((0, "zone"), (1, "channel")):
            while here[i] != target[i]:
                if why := self._busy():
                    raise x.Declined("%s It stayed on zone %d, channel %d." % (why, *here))
                up = target[i] > here[i]
                now, steps = self._change(STEPS[kind + ("_up" if up else "_down")], bytes(4), here), steps + 1
                moved = now[i] > here[i] if up else now[i] < here[i]        # not moved, or around to the other end
                passed = now[i] > target[i] if up else now[i] < target[i]
                if not moved or passed or steps >= MOST_STEPS or (i == 1 and now[0] != zone):
                    raise x.Declined("The radio has no zone %d, channel %d. It is on zone %d, channel %d." % (*target, *now))
                here = now
        return here
