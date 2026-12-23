# XPR Bluetooth Remote

Watch and control a Motorola XPR 7550 over Bluetooth from a Raspberry Pi or another Linux computer.

The radio's Bluetooth offers a small network connection. Over it, the radio tells what its screen shows, who is talking and
which channel it is on, and it takes requests to change the channel. This project is a Python library, a command line tool
and a small web page for that, with notes on how it works.

<img src="docs/web-page.png" width="330" alt="The web page: the radio's screen, the caller's ID, signal, battery and buttons for zone and channel">

## What it does

- **Live screen:** the lines on the radio's display, as they change
- **Channel:** the zone and channel numbers, also when you turn the knob
- **Calls:** the caller's DMR ID and the talkgroup
- **Radio:** signal strength, low battery, volume, backlight, model, serial number and firmware
- **Channel control:** one channel or zone up or down, or straight to a zone and channel by number
- **Everything else the radio says,** as raw data for your own research

## What it does not do

- It **cannot program the radio** or change any setting stored in it.
- It **cannot transmit** or press the push-to-talk button.
- It carries **no audio**.

The library holds a short list of the requests it may send and refuses all others.

## What you need

- A Motorola XPR 7550 with Bluetooth on. Other MOTOTRBO radios may work, but have not been tried. See
  [Tested radios](#tested-radios).
- A Linux computer with Bluetooth and BlueZ, such as a Raspberry Pi 4 with Raspberry Pi OS
- Python 3.10 or newer. Nothing else has to be installed with it.
- **Your own login key.** The radio asks for one before it talks. It belongs to Motorola, so it is not included here. Read
  [The login key](docs/LOGIN-KEY.md) first, because nothing works without it.

## Quick start

```bash
sudo apt install -y git python3-venv
git clone https://github.com/accardmi23322/xpr-bluetooth-remote.git
cd xpr-bluetooth-remote
python3 -m venv .venv
.venv/bin/pip install .
```

Pair the radio ([how](docs/SETUP.md#pair-the-radio)), then save your key and look at the radio. Replace the address with
your radio's:

```bash
.venv/bin/xpr-remote list
.venv/bin/xpr-remote set-key
.venv/bin/xpr-remote --radio 00:11:22:33:44:55 status
```

Run it as your normal user. It uses `sudo` by itself for the few commands that open the Bluetooth network connection, so it
may ask for your password.

## Commands

| Command | What it does |
|---|---|
| `list` | Shows the paired Bluetooth devices and their addresses |
| `set-key` | Saves your login key |
| `status` | Shows the radio once. `--json` for programs |
| `watch` | Shows the screen, calls and changes as they happen |
| `events` | Prints everything the radio says, one JSON object per line |
| `channel-up`, `channel-down`, `zone-up`, `zone-down` | One step, like turning the knob |
| `go 2 5` | Tunes to zone 2, channel 5 |
| `web` | Shows the radio on a web page. `--control` adds the buttons |

[Using it](docs/USAGE.md) explains each one.

## In your own program

```python
from xpr_remote import open_radio

with open_radio("00:11:22:33:44:55") as radio:
    radio.go_to(2, 5)
    radio.listen(10)
    print(radio.state.screen, radio.state.call)
```

See the [library guide](docs/LIBRARY.md) and the [examples](examples).

## Tested radios

| Radio | Firmware | Connection | Result |
|---|---|---|---|
| XPR 7550 | R02.40.02 | Bluetooth | Screen, calls, signal, channel and changing the channel, also while receiving |
| XPR 7550 | R02.40.20 | Bluetooth | The same, and changing the zone |

If you try another one, please open an issue with the model, the firmware and what happened. Leave out serial numbers, radio
IDs and keys.

## Documentation

- [Setup](docs/SETUP.md): install, pair, and run it at startup
- [The login key](docs/LOGIN-KEY.md)
- [Using it](docs/USAGE.md)
- [Library guide](docs/LIBRARY.md)
- [Protocol notes](docs/PROTOCOL.md): what was found and how sure it is
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Changes](CHANGELOG.md)

## Good to know

Use it only with radios that you own or may work on. You are responsible for following the rules of your license and your
country. It comes without any warranty; see the [license](LICENSE).

This is an independent hobby project. It is not made, endorsed or supported by Motorola Solutions. MOTOROLA, MOTOTRBO and
XPR are trademarks of their owners and are used only to say which radios this works with.

## License and credits

GPL-3.0-or-later. The login and the message framing build on the work of others; see [Credits](CREDITS.md).

By Mike Accardi, W7MFA. [w7mfa.com](https://www.w7mfa.com)
