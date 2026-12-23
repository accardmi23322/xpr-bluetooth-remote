# Setup

These steps are for a Raspberry Pi with Raspberry Pi OS. Other Linux computers with BlueZ work the same way.

## Install

```bash
sudo apt update
sudo apt install -y git python3-venv bluez
git clone https://github.com/accardmi23322/xpr-bluetooth-remote.git
cd xpr-bluetooth-remote
python3 -m venv .venv
.venv/bin/pip install .
```

To type `xpr-remote` without the folder in front of it:

```bash
sudo ln -s "$PWD/.venv/bin/xpr-remote" /usr/local/bin/xpr-remote
```

## Pair the radio

1. On the radio, open **Menu, Bluetooth**, turn Bluetooth on, and choose **Find Me**.
2. On the Pi, start the Bluetooth tool:

   ```bash
   bluetoothctl
   ```

3. Type these lines one at a time. Wait until the radio appears in the list before you go on, and use its address:

   ```
   power on
   pairable on
   scan on
   pair 00:11:22:33:44:55
   scan off
   info 00:11:22:33:44:55
   pairable off
   quit
   ```

   Accept the pairing on the radio if it asks.
4. Check the answer to `info`. It must say both **Paired: yes** and **Bonded: yes**. If Bonded says no, the pairing was not
   saved: `pairable on` was missing. Remove the radio (`remove` and its address), remove the Pi on the radio, and pair again.

You do not have to connect it here. `xpr-remote` opens the connection when it needs it and closes it afterward.

## Save the login key

Read [The login key](LOGIN-KEY.md), then:

```bash
xpr-remote set-key
```

## Try it

```bash
xpr-remote list
export XPR_REMOTE_RADIO=00:11:22:33:44:55
xpr-remote status
```

To keep the address for next time, add the `export` line to `~/.bashrc`.

## Run the web page at startup

The page needs `sudo` without a password for the Bluetooth connection when nobody is there to type one. Raspberry Pi OS may
already be set up that way. If not, this service runs it as root instead, with your key file. Replace `pi` with your user
name in all three places, and use your radio's address:

```bash
sudo tee /etc/systemd/system/xpr-remote.service >/dev/null <<'UNIT'
[Unit]
Description=XPR Bluetooth Remote
After=bluetooth.service network.target

[Service]
Environment=XPR_REMOTE_RADIO=00:11:22:33:44:55
Environment=XPR_REMOTE_KEY_FILE=/home/pi/.config/xpr-remote/login.key
Environment=PYTHONUNBUFFERED=1
WorkingDirectory=/home/pi/xpr-bluetooth-remote
ExecStart=/home/pi/xpr-bluetooth-remote/.venv/bin/xpr-remote web
Restart=on-failure
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now xpr-remote
```

See how it goes with `sudo journalctl -u xpr-remote -f`. While it runs it holds the radio's connection, so stop it before you
use the other commands: `sudo systemctl stop xpr-remote`.

## Update or remove

```bash
cd xpr-bluetooth-remote
git pull
.venv/bin/pip install .
```

To remove it, delete the folder and `~/.config/xpr-remote`. If you made them, also remove `/usr/local/bin/xpr-remote` and the
service.
