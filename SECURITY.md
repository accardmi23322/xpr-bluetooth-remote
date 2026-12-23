# Security

- The web page has **no sign-in**. It listens only on the computer it runs on unless you start it with `--host`, and changes
  channels only with `--control`. Do not put it on the internet. For use from elsewhere, put it behind something that asks for
  a sign-in, such as a VPN.
- The login key is saved in `~/.config/xpr-remote/login.key`, readable only by you. Never share it.
- `sudo` is used only to open and close the Bluetooth network connection (`busctl` and `ip`).

To report a security problem, use **Security, Report a vulnerability** on GitHub instead of a public issue.
