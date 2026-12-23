# SPDX-License-Identifier: GPL-3.0-or-later
"""Write each call to a CSV file: python examples/log_calls.py 00:11:22:33:44:55 calls.csv"""
import csv
import sys
import time

from xpr_remote import RadioError, open_radio


def main(address, file):
    last = None

    def heard(event):
        nonlocal last
        if event["what"] != "call":
            return
        call = (event["radio_id"], event["talkgroup"]) if event["active"] else None
        if call and call != last:
            row = [time.strftime("%Y-%m-%d %H:%M:%S"), *call]
            print(*row)
            with open(file, "a", newline="") as f:
                csv.writer(f).writerow(row)
        last = call

    while True:
        try:
            with open_radio(address, heard) as radio:
                while True:
                    radio.refresh()
                    radio.listen(10)
        except RadioError as why:
            print(why, "Trying again in 10 seconds.", file=sys.stderr)
            time.sleep(10)


if __name__ == "__main__":
    try:
        main(*sys.argv[1:3])
    except KeyboardInterrupt:
        pass
