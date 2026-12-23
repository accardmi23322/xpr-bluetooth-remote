# Protocol notes

What was found on two XPR 7550 radios with firmware R02.40.02 and R02.40.20, over Bluetooth, in December 2026.
**Confirmed** means seen on these radios and checked against the radio itself. **Tentative** means it fits what was seen, but
other explanations are possible. All numbers are hex unless they say otherwise, and all fields are big endian.

## The connection

- The radio offers a Bluetooth network (PAN, role NAP). BlueZ opens it with `Network1.Connect "nap"` and gives a `bnep`
  interface. **Confirmed**
- The radio is 192.168.11.1. The computer uses 192.168.11.2, set by hand. **Confirmed**
- TCP port 8002 (decimal) carries XNL messages. **Confirmed**

## XNL

Each message has a 14 byte header:

| Bytes | Field |
|---|---|
| 0 to 1 | Length of everything after this field |
| 2 to 3 | Opcode |
| 4 | Protocol: 0 for XNL itself, 1 for XCMP |
| 5 | Flags: a counter from 0 to 7 in data messages |
| 6 to 7 | Destination |
| 8 to 9 | Source |
| 10 to 11 | Transaction number |
| 12 to 13 | Payload length |

The login: **Confirmed**

1. The radio sends its master status (0002) as soon as the connection opens. The source is its address.
2. The computer asks for a challenge (0004).
3. The radio answers (0005) with a temporary address and 8 random bytes.
4. The computer sends the encrypted challenge from that address (0006), after the bytes `00 00 0A 00`.
5. The radio answers (0007) with the computer's address in bytes 2 and 3 of the payload.

The cipher has the shape of TEA with 32 rounds, but its own step constant. The key is not given here; see
[The login key](LOGIN-KEY.md).

After that, XCMP travels in data messages (000B). The receiver may acknowledge each one (000C) with the same protocol, flags and
transaction. The radio does not send messages again when they are not acknowledged. **Confirmed**

## XCMP

The payload starts with a 2 byte opcode. A request is `0xxx`, its answer `8xxx` with a result byte first (00 is success), and
what the radio says by itself is `Bxxx`.

### Requests used here

| Request | Arguments | Answer after the result byte | |
|---|---|---|---|
| 000F version | `00` | Text | Confirmed |
| 000E status | `07` model, `08` serial | The item, then text | Confirmed |
| 000E status | `02` signal | `02`, dBm below zero, 1/256 steps | Tentative |
| 000E status | `04` low battery | `04`, then 0 or 1 | Tentative |
| 040D channel | `80 00 00 00 00` | `80`, zone, channel (2 bytes each) | Confirmed |

Other status items exist. Notes from other projects say that asking for some of them restarted an XPR 5500, so this project does
not try them.

### Changing the channel (040D)

The first argument is a function. The other four bytes are 0, except for function 05.

| Function | What it does | |
|---|---|---|
| 01, 02 | Zone up, zone down | Confirmed |
| 03, 04 | Channel up, channel down | Confirmed |
| 05 | To a zone and channel (2 bytes each) | Confirmed within a zone |
| 06, 07 | Named "set channel" and "set zone" by Moto.Net | Not tried. Tests by Digital Dash on an XPR 5550 found that 07 answers with success and does nothing |
| 80 | Only asks | Confirmed |

- Function 05 took about 0.9 seconds from channel 7 to channel 13 of a zone. Single steps took about 0.7 to 2 seconds each.
- A zone and channel that do not exist are declined with result 04.
- The answer to a step can be late while the radio is busy with its screen. The step may have been taken all the same, so ask
  where the radio is before sending it again.
- Past the last channel of a zone comes the first one.

### Zone numbers

Zones have a number of their own. It is neither the order of their names nor the order in which they were made, and an empty
zone counts too. On one of the radios, the first zone with channels in it was number 2. **Confirmed**

### What the radio says by itself

These arrive without asking for them.

| Opcode | Meaning | Content | |
|---|---|---|---|
| B400 | Device init | Sent after the login | Tentative |
| B401 | Screen line | Line, `01`, length (2 bytes), UTF-16 text | Confirmed |
| B402 | Indicator | | Not decoded |
| B406 | Volume | The third byte follows the knob | Tentative |
| B407 | Speaker | | Not decoded |
| B409 | Tone | | Not decoded |
| B40D | Channel | Zone, channel (2 bytes each) | Confirmed |
| B40E | Microphone | See below | Tentative |
| B410 | Battery level | | Not decoded |
| B411 | Backlight | Second byte: 00 is off | Tentative |
| B415 | Key | | Not decoded |
| B41E | Call | See below | Tentative |
| B457 | Unknown | Comes with each channel change | Not decoded |

**Screen lines.** The text has terminal style codes in it: `ESC [ row ; column H` for the place and `ESC [ 0 or 1 ; r ; g ; b M`
for the background or text color. Line 3 holds the channel name and line 4 the labels above the two soft keys. During a call
the caller's ID appears on line 4. A line is sent only when it changes, so a new connection starts with an empty screen.

**Calls.** Function, call type, address type, address size, the address of the radio that is talking, then the group. The call
types are listed below. With address type 1, the address is the DMR ID, and the last 3 bytes of the group are the talkgroup. FM
calls have no ID.

| Call type | Seen |
|---|---|
| 01 | A received call starts |
| 02 | The talker is known, received or our own |
| 03 | The call ends |
| 04 | Our own call starts |
| 07, 08 | Near the end of a DMR call |

**Microphone.** The third byte is `11` when the push-to-talk is pressed and `00` when it is released. The second byte was `01` on a
DMR channel and `00` on FM. It comes about 0.1 seconds before call type 04. During 10 minutes of only receiving, with 214 call
messages, it never came. Seen on one radio, firmware R02.40.02.

When the channel is changed during a received call, the radio does not say that the call ended.

## Open questions

- The fields of B402, B410, B415 and B457
- Whether function 05 also jumps to another zone. The tool tries it, and falls back to steps when it is declined
- Which other MOTOTRBO radios offer the same connection
