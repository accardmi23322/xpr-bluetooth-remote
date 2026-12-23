# The login key

When a program connects, the radio sends a random challenge and expects the right answer. Working out that answer takes a
key. Without it, the radio closes the connection.

**The key is not part of this project.** It belongs to Motorola. It is used by Motorola's own software for these radios, such
as the Customer Programming Software (CPS), which has to log in to the radio the same way. You need your own properly licensed
copy of that software and the right to use the key. Whether you may do so depends on your license agreement and the law where
you live, so check both.

This project does not explain how to take the key out of Motorola's software. Please don't ask for the key in an issue, and
don't post it.

## Save your key

The key is five numbers of eight hex digits each, in this order:

1. the cipher's step constant
2. to 5. the four words of the key

```bash
xpr-remote set-key
```

Type or paste the five numbers on one line, with spaces between them. They are not shown. The file is
`~/.config/xpr-remote/login.key`, and only you can read it. To keep it somewhere else, set `XPR_REMOTE_KEY_FILE` to the
file's full path.

An example of the form, with made up numbers that will not work:

```
11111111 22222222 33333333 44444444 55555555
```

If the radio answers "did not accept the login", one of the numbers is wrong or they are in another order.
