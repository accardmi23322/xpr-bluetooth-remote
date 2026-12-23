# SPDX-License-Identifier: GPL-3.0-or-later
"""The Bluetooth network connection (PAN) to a paired radio, through BlueZ on Linux.

Opening it changes network settings, so those few commands run through sudo unless the program already runs as root.
"""
from contextlib import contextmanager
import ipaddress
import json
import os
import re
import signal
import socket
import subprocess
import sys

from . import loginkey
from .protocol import RadioError
from .radio import Radio

RADIO, LOCAL, PORT = "192.168.11.1", "192.168.11.2/24", 8002
MAC = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")


class LinkError(RadioError):
    """The Bluetooth connection could not be opened."""


def _run(*args, root=False, timeout=30):
    command = (["sudo"] if root and os.geteuid() else []) + list(args)
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise LinkError(f"{command[0]} is not installed. This needs Linux with BlueZ.") from exc
    except subprocess.TimeoutExpired as exc:
        raise LinkError("Bluetooth did not answer in time. Is the radio on, with Bluetooth on?") from exc
    if done.returncode:
        raise LinkError((done.stderr.strip() or "A system command failed.")[:300])
    return done.stdout.strip()


def _path(address, adapter="hci0"):
    if not MAC.fullmatch(address or ""):
        raise LinkError("That is not a Bluetooth address. It looks like 00:11:22:33:44:55.")
    return f"/org/bluez/{adapter}/dev_" + address.upper().replace(":", "_")


def _property(path, interface, name):
    return _run("busctl", "get-property", "org.bluez", path, "org.bluez." + interface, name)


def paired_devices():
    """The devices paired with this computer: [(address, name)]."""
    text = _run("bluetoothctl", "devices", "Paired", timeout=10)
    return re.findall(r"^Device (\S+) (.*)$", text, re.M)


@contextmanager
def link(address, adapter="hci0"):
    """Open the Bluetooth network connection while the block runs. One that is already open is used and left open."""
    path = _path(address, adapter)
    try:
        paired = _property(path, "Device1", "Paired") == "b true"
    except LinkError:
        paired = False
    if not paired:
        raise LinkError("That radio is not paired with this computer. See docs/SETUP.md.")
    if _property(path, "Network1", "Connected") == "b true":
        yield
        return
    local = str(ipaddress.ip_interface(LOCAL).ip)
    if any(a.get("local") == local for item in json.loads(_run("ip", "-j", "address", "show")) for a in item.get("addr_info", [])):
        raise LinkError(f"{local} is already in use on this computer. Is another radio connected?")
    undo = []
    try:
        answer = _run("busctl", "--timeout=25", "call", "org.bluez", path, "org.bluez.Network1", "Connect", "s", "nap", root=True)
        undo.append(("busctl", "call", "org.bluez", path, "org.bluez.Network1", "Disconnect"))
        found = re.fullmatch(r's "(bnep[0-9]+)"', answer)
        if not found:
            raise LinkError("BlueZ opened an unexpected network interface.")
        name = found[1]
        _run("ip", "link", "set", "dev", name, "up", root=True)
        _run("ip", "address", "add", LOCAL, "dev", name, "noprefixroute", root=True)
        _run("ip", "route", "add", RADIO + "/32", "dev", name, "src", local, root=True)
        yield
    finally:                                         # the address and route go away with the interface
        for args in reversed(undo):
            try:
                _run(*args, root=True)
            except LinkError as exc:
                print("Closing the Bluetooth connection:", exc, file=sys.stderr)


@contextmanager
def open_radio(address, on_event=None, key=None, acknowledge=True, adapter="hci0"):
    """Connect to a paired radio and log in: `with open_radio("00:11:22:33:44:55") as radio: ...`
    key: the five numbers of the login key, when it should not come from the saved file."""
    key = key or loginkey.load()
    with link(address, adapter):
        try:
            sock = socket.create_connection((RADIO, PORT), timeout=8, source_address=(str(ipaddress.ip_interface(LOCAL).ip), 0))
        except OSError as exc:
            raise LinkError("The radio is connected, but does not answer. Close other programs that use it, then try again.") from exc
        with sock:
            yield Radio(sock, key, on_event, acknowledge)


def stop_on_sigterm():
    """End the way Ctrl+C does when a service manager stops the program, so the Bluetooth connection is closed."""
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
