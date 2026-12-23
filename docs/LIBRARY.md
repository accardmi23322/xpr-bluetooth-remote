# Library guide

```python
from xpr_remote import open_radio, Declined, RadioError

def heard(event):
    if event["what"] == "call" and event["active"]:
        print("Call from", event["radio_id"])

try:
    with open_radio("00:11:22:33:44:55", on_event=heard) as radio:
        print(radio.refresh())
        try:
            print(radio.go_to(2, 5))
        except Declined as why:
            print(why)
        while True:
            radio.listen(5)
            radio.refresh()
except RadioError as why:
    print("Lost the radio:", why)
```

## `open_radio(address, on_event=None, key=None, acknowledge=True, adapter="hci0")`

Opens the Bluetooth connection, logs in and gives a `Radio`. Closes both at the end of the `with` block. A Bluetooth network
connection that was already open is used and left open. `key` is a tuple of five numbers, when it should not come from the
saved file.

## `Radio`

| | |
|---|---|
| `state` | What is known, see below |
| `listen(seconds)` | Takes in what the radio says for that long |
| `refresh()` | Asks for channel, signal and battery. Returns `state` |
| `where()` | Asks for the place. Returns `(zone, channel)` |
| `step(name)` | `"channel_up"`, `"channel_down"`, `"zone_up"` or `"zone_down"`. Returns `(zone, channel)` |
| `go_to(zone, channel)` | By number. Returns `(zone, channel)` |
| `in_call()` | Whether a call is on |
| `receiving()` | Whether that call is surely someone else's |
| `transmitting()` | Whether the push-to-talk is pressed |

`step` and `go_to` leave a call that is only received. While the radio transmits, or when it is not sure whose call it is, they
raise `Declined`.

**Call `listen` or `refresh` often.** Nothing runs in the background: messages wait until you take them in. A `Radio` belongs to
one thread. `web.py` shows how to share one between several.

## `State`

`model`, `serial`, `firmware`, `zone`, `channel`, `screen` (line number: text), `call` (`{"radio_id", "talkgroup"}` or None),
`transmitting`, `rssi` in dBm, `low_battery`, `volume` and `backlight`. None means not known yet. Volume and backlight are known only after
they change. `as_dict()` gives it as a dictionary.

On an FM channel, a call has no radio ID and no talkgroup.

## Events

`on_event` gets a dictionary for each thing the radio says by itself:

| `what` | Also has |
|---|---|
| `"channel"` | `zone`, `channel` |
| `"screen"` | `line`, `text` |
| `"call"` | `active`, `type`, `radio_id`, `talkgroup` |
| `"microphone"` | `on`: the push-to-talk is pressed |
| `"volume"` | `level` |
| `"backlight"` | `on` |
| `None` | `xcmp`, `payload` (hex): not decoded |

Do not call the radio from inside `on_event`. Note what happened, and act after `listen` returns.

## Errors

All are a `RadioError`:

| Error | Meaning |
|---|---|
| `LinkError` | The Bluetooth connection could not be opened |
| `KeyMissing` | There is no usable login key |
| `Declined` | The radio said no: no such channel, the radio is transmitting, or a wrong key |
| `NoAnswer` | No answer in time. The connection may be fine |
| `ConnectionLost` | The connection is gone. Open it again |
| `NotAllowed` | A request that this library does not send |
