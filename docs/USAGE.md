# Using it

Every command that talks to the radio needs its address, either as `--radio 00:11:22:33:44:55` before the command or in
`XPR_REMOTE_RADIO`. The examples leave it out. End `watch`, `events` and `web` with **Ctrl+C**, so that the Bluetooth
connection is closed.

Only one program at a time can use a radio. Opening the connection takes a few seconds.

## Look once

```bash
xpr-remote status
xpr-remote status --json
```

The radio sends a screen line only **when it changes**. Right after connecting, the screen can be empty until you change the
channel, press a key or a call comes in. The channel numbers are always right, because they are asked for.

## Watch

```bash
xpr-remote watch
```

Prints the radio each time something changes. Signal and battery are asked for every 10 seconds.

## Change the channel

```bash
xpr-remote channel-up
xpr-remote zone-down
xpr-remote go 2 5
```

- `go` takes numbers: the zone, then the channel in that zone. It goes there directly. If the radio declines that, it steps
  there and checks after each step.
- **Zone numbers are the radio's own** and may not match the order you see. An empty zone counts too. To find a zone's number,
  select it on the radio and run `xpr-remote status`.
- You can leave a call that the radio only receives. While you transmit, it refuses. A call that was already on when the
  program connected could be your own, so it refuses that too.
- **The radio tells about the push-to-talk only when you press or release it.** A command that connects while you already hold it
  cannot know, so do not start one while you transmit. The web page stays connected and does notice.
- Each command prints where the radio really is afterward.

## The web page

```bash
xpr-remote web
xpr-remote web --control
```

Open the address that it prints, on the same computer. `--control` adds the buttons.

To open it from another computer at home, give the Pi's own address:

```bash
xpr-remote web --control --host 192.168.1.50
```

**There is no sign-in.** Everyone who can reach that address can use the page. Never open it to the internet.

If the radio is switched off or out of range, the page says so and tries again every few seconds.

## Raw messages

```bash
xpr-remote events > session.log
```

One JSON object per line. Messages whose meaning is known have a name in `what`. The others have their XCMP code and content
in hex, which is a good start for finding out what they mean. The log can hold radio IDs, so look through it before you share it.

## Options

| Option | What it does |
|---|---|
| `--adapter hci1` | Uses another Bluetooth adapter |
| `--no-ack` | Does not acknowledge the radio's messages. For experiments |
