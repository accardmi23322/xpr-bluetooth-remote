# SPDX-License-Identifier: GPL-3.0-or-later
"""Tune by a name of your own: python examples/tune_by_name.py 00:11:22:33:44:55 repeater"""
import sys

from xpr_remote import open_radio

PLACES = {"repeater": (2, 1), "hotspot": (2, 3), "simplex": (3, 1)}        # your radio's zone and channel numbers

if __name__ == "__main__":
    with open_radio(sys.argv[1]) as radio:
        print("Zone %d, channel %d" % radio.go_to(*PLACES[sys.argv[2]]))
