# Contributing

Reports from other radios are the most useful thing you can add. Open an issue with the model, the firmware, the command you
ran and what it printed.

**Before you post anything,** take out serial numbers, Bluetooth addresses, radio IDs and callsigns of other people. Never post
login keys, codeplugs, or files and code from Motorola's software. They will be removed.

To change the code:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest
```

The tests use a simulated radio, so they run on any computer.

- Keep the list of allowed requests (`ALLOWED` in `protocol.py`) short. Changes that program the radio, transmit, or ask it for
  unknown status items are not accepted. Unknown items are said to restart some radios.
- Never send a change twice without looking first where the radio is.
- Put new findings in `docs/PROTOCOL.md`, with the radio and firmware, and say whether they are confirmed.
- Contributions are under the project's license, GPL-3.0-or-later.
