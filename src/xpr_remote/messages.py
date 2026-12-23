# SPDX-License-Identifier: GPL-3.0-or-later
"""What the radio's own messages mean. Layouts marked "tentative" in docs/PROTOCOL.md may be wrong on other radios."""
import re

NAMES = {0xB400: "device init", 0xB401: "screen", 0xB402: "indicator", 0xB405: "button", 0xB406: "volume",
         0xB407: "speaker", 0xB408: "transmit power", 0xB409: "tone", 0xB40D: "channel", 0xB40E: "microphone",
         0xB40F: "scan", 0xB410: "battery level", 0xB411: "backlight", 0xB413: "emergency", 0xB415: "key",
         0xB41C: "remote radio control", 0xB41E: "call"}
_FORMAT = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CALL_RECEIVING, CALL_ENDED, CALL_TRANSMITTING = 1, 3, 4       # call types: the first starts a received call, the last our own


def decode(xcmp, payload):
    """One message as a dictionary with "what" (its name), or None when its layout is not known.
    payload is the XCMP message without its two opcode bytes."""
    p = payload
    if xcmp == 0xB401 and len(p) >= 4:                    # line, 01, length (2 bytes), UTF-16 with formatting codes
        raw = p[4:4 + int.from_bytes(p[2:4], "big")]
        text = _FORMAT.sub("", raw[:len(raw) // 2 * 2].decode("utf-16-be", errors="replace"))
        text = "".join(c for c in text if c.isprintable() and not 0xE000 <= ord(c) <= 0xF8FF)
        return {"what": "screen", "line": p[0], "text": text.strip()}
    if xcmp == 0xB40D and len(p) >= 4:
        return {"what": "channel", "zone": int.from_bytes(p[:2], "big"), "channel": int.from_bytes(p[2:4], "big")}
    if xcmp == 0xB41E and len(p) >= 4:
        call, size = {"what": "call", "active": p[1] != CALL_ENDED, "type": p[1], "radio_id": None, "talkgroup": None}, p[3]
        if p[2] == 1 and len(p) >= 4 + size:              # a MOTOTRBO address: the ID of the radio that is talking
            call["radio_id"] = int.from_bytes(p[4:4 + size], "big")
            rest = p[4 + size:]
            if len(rest) >= 3:
                call["talkgroup"] = int.from_bytes(rest[-3:], "big")
        return call
    if xcmp == 0xB40E and len(p) >= 3:                    # 11 when keyed, 00 when released
        return {"what": "microphone", "on": p[2] != 0}
    if xcmp == 0xB406 and len(p) >= 3:
        return {"what": "volume", "level": p[2]}
    if xcmp == 0xB411 and len(p) >= 2:
        return {"what": "backlight", "on": p[1] != 0}
    return None
