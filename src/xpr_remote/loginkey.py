# SPDX-License-Identifier: GPL-3.0-or-later
"""The login key. It is Motorola's, so it is not part of this project: each user supplies their own. See docs/LOGIN-KEY.md.

It is five 32 bit numbers in hex: the cipher's step constant, then the four words of the key.
"""
import os
from pathlib import Path
import re

from .protocol import RadioError


class KeyMissing(RadioError):
    """No usable login key was found."""


def path():
    if os.environ.get("XPR_REMOTE_KEY_FILE"):
        return Path(os.environ["XPR_REMOTE_KEY_FILE"])
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "xpr-remote" / "login.key"


def parse(text):
    """The five numbers as a tuple. Spaces, commas, line breaks, 0x and # comments are all fine."""
    words = re.split(r"[\s,]+", re.sub(r"#.*", "", text).strip())
    if len(words) != 5 or not all(re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{8}", w) for w in words):
        raise KeyMissing("The login key is five numbers of eight hex digits each. See docs/LOGIN-KEY.md.")
    return tuple(int(w, 16) for w in words)


def load():
    try:
        return parse(path().read_text(encoding="ascii"))
    except FileNotFoundError:
        raise KeyMissing(f"There is no login key yet. Save yours with: xpr-remote set-key (it goes to {path()}).") from None
    except (OSError, UnicodeError) as exc:
        raise KeyMissing(f"The login key in {path()} could not be read.") from exc


def save(text):
    """Check and save the key so that only this user can read it. Returns the file's path."""
    words, target = parse(text), path()
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.unlink(missing_ok=True)
    with open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
        f.write(" ".join("%08X" % w for w in words) + "\n")
    return target
