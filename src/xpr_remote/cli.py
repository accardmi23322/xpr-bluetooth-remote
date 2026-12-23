# SPDX-License-Identifier: GPL-3.0-or-later
"""The command line tool: xpr-remote."""
import argparse
import getpass
import json
import os
import sys
import time

from . import __version__, bluetooth, loginkey, web
from .protocol import RadioError
from .radio import STEPS

REFRESH = 10                    # seconds between questions about signal and battery while watching


def summary(state):
    """The state as lines of text."""
    call = "transmitting" if state.transmitting else state.call and " ".join(filter(None, (f"from {state.call['radio_id']}" if state.call["radio_id"] else "on the air",
                                                 f"on talkgroup {state.call['talkgroup']}" if state.call["talkgroup"] else "")))
    rows = [("Radio", " ".join(filter(None, (state.model, state.firmware)))),
            ("Place", f"zone {state.zone}, channel {state.channel}" if state.zone is not None else None),
            ("Screen", " | ".join(t for _, t in sorted(state.screen.items()) if t)),
            ("Call", call), ("Signal", f"{state.rssi} dBm" if state.rssi is not None else None),
            ("Battery", None if state.low_battery is None else "low" if state.low_battery else "OK"),
            ("Volume", None if state.volume is None else str(state.volume))]
    return "\n".join(f"{name:8} {value}" for name, value in rows if value)


def watch(radio, shown=print):
    """Print the state each time something in it changes, until Ctrl+C."""
    last, asked = None, 0.0
    while True:
        if time.monotonic() - asked >= REFRESH:
            radio.refresh()
            asked = time.monotonic()
        text = summary(radio.state)
        if text != last:
            shown(time.strftime("%H:%M:%S") + "\n" + text + "\n")
            last = text
        radio.listen(0.5)


def number(text):
    value = int(text)
    if not 1 <= value <= 1000:
        raise argparse.ArgumentTypeError("a number from 1")
    return value


def parser():
    p = argparse.ArgumentParser(prog="xpr-remote", description="Watch and control a Motorola XPR 7550 over Bluetooth.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-r", "--radio", metavar="ADDRESS", default=os.environ.get("XPR_REMOTE_RADIO"),
                   help="the radio's Bluetooth address (or set XPR_REMOTE_RADIO)")
    p.add_argument("--adapter", default="hci0", help="the Bluetooth adapter (default: hci0)")
    p.add_argument("--no-ack", action="store_true", help="do not acknowledge the radio's messages")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("list", help="show the paired Bluetooth devices and their addresses")
    sub.add_parser("set-key", help="save your login key (asked for, not shown)")
    s = sub.add_parser("status", help="show the radio's channel, signal and battery once")
    s.add_argument("--json", action="store_true", help="print JSON")
    sub.add_parser("watch", help="show the screen, calls and changes as they happen")
    sub.add_parser("events", help="print everything the radio says, one JSON object per line")
    for name in STEPS:
        sub.add_parser(name.replace("_", "-"), help=name.replace("_", " ").capitalize())
    s = sub.add_parser("go", help="tune to a zone and channel by number")
    s.add_argument("zone", type=number)
    s.add_argument("channel", type=number)
    s = sub.add_parser("web", help="show the radio on a web page on this computer")
    s.add_argument("--port", type=int, default=8755)
    s.add_argument("--host", default="127.0.0.1", help="address to listen on (default: this computer only). There is no sign-in.")
    s.add_argument("--control", action="store_true", help="also allow the page to change the channel")
    return p


def run(args):
    if args.command == "list":
        found = bluetooth.paired_devices()
        print("\n".join(f"{address}  {name}" for address, name in found) or "Nothing is paired yet. See docs/SETUP.md.")
        return
    if args.command == "set-key":
        text = getpass.getpass("Login key (five hex numbers, not shown): ") if sys.stdin.isatty() else sys.stdin.read()
        print("Saved to", loginkey.save(text))
        return
    if not args.radio:
        raise RadioError("Which radio? Add --radio ADDRESS, or set XPR_REMOTE_RADIO. xpr-remote list shows the addresses.")
    opened = {"acknowledge": not args.no_ack, "adapter": args.adapter}
    if args.command == "web":
        web.serve(lambda: bluetooth.open_radio(args.radio, **opened), args.host, args.port, args.control)
        return

    def tell(event):
        print(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **event}), flush=True)
    with bluetooth.open_radio(args.radio, tell if args.command == "events" else None, **opened) as radio:
        if args.command == "status":
            radio.refresh()
            radio.listen(3)                          # the radio may still be sending its screen
            print(json.dumps(radio.state.as_dict(), indent=2) if args.json else summary(radio.state))
        elif args.command == "watch":
            watch(radio)
        elif args.command == "events":
            while True:
                radio.refresh()
                radio.listen(REFRESH)
        else:
            place = radio.go_to(args.zone, args.channel) if args.command == "go" else radio.step(args.command.replace("-", "_"))
            print("Zone %d, channel %d" % place)


def main(argv=None):
    args = parser().parse_args(argv)
    bluetooth.stop_on_sigterm()
    try:
        run(args)
    except KeyboardInterrupt:
        return 0
    except RadioError as exc:
        print("xpr-remote:", exc, file=sys.stderr)
        return 1
    return 0
