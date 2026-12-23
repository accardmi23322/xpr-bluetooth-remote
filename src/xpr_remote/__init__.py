# SPDX-License-Identifier: GPL-3.0-or-later
"""Watch and control a Motorola XPR 7550 over Bluetooth. Reads, and changes channel and zone; nothing else."""
from .bluetooth import LinkError, open_radio
from .loginkey import KeyMissing
from .protocol import ConnectionLost, Declined, NoAnswer, NotAllowed, RadioError
from .radio import Radio, State
from .version import __version__

__all__ = ["__version__", "open_radio", "Radio", "State", "RadioError", "NoAnswer", "Declined", "ConnectionLost", "NotAllowed", "LinkError",
           "KeyMissing"]
