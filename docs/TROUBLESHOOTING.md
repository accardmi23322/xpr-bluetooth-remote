# Troubleshooting

| It says | Try this |
|---|---|
| There is no login key yet | Read [The login key](LOGIN-KEY.md), then `xpr-remote set-key` |
| The radio did not accept the login | Check the five numbers and their order |
| That radio is not paired | [Pair it](SETUP.md#pair-the-radio), and check that `info` says **Bonded: yes** |
| Bluetooth did not answer in time, or Host is down | Turn the radio and its Bluetooth on, and bring it closer |
| The radio is connected, but does not answer | Close other programs that use the radio, such as CPS on a computer, then switch the radio off and on |
| 192.168.11.2 is already in use | Another radio is connected. Only one can be at a time |
| busctl or bluetoothctl is not installed | `sudo apt install -y bluez`. This needs Linux with systemd |
| The radio is transmitting | Release the push-to-talk. Nothing is changed while you transmit |
| The radio is in a call that may be its own | Wait until it ends. This also shows for a call that was on before the program connected |
| The radio has no zone 2, channel 9 | The zone has fewer channels, or its number is another one. See [zone numbers](USAGE.md#change-the-channel) |

**The screen is empty.** The radio sends a line only when it changes. Turn the channel knob once.

**The pairing is gone after a restart.** It was not bonded. Pair again with `pairable on`, as in [Setup](SETUP.md#pair-the-radio).

**The connection stayed open after a crash.** Close it by hand with your radio's address, with underscores:

```bash
sudo busctl call org.bluez /org/bluez/hci0/dev_00_11_22_33_44_55 org.bluez.Network1 Disconnect
```

**See what Bluetooth says:** `sudo journalctl -u bluetooth -n 50`

Still stuck? Open an issue with the model, the firmware, the command and what it printed. Leave out your key, serial number,
Bluetooth address and radio IDs.
