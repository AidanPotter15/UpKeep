# Working on Upkeep

Upkeep needs only Python 3 and PyQt6, and there is nothing to build. From a clone:

```bash
python3 upkeep.py            # run it (uses your real settings and systems)
python3 -m unittest          # run the tests
```

Close the installed Upkeep first, because only one copy can be open at a time.

## Where things are

| To change... | Look in |
| --- | --- |
| what an update does on a machine | `upkeep_app/shell/worker.sh` (the steps are listed at the bottom) |
| how an update or reboot is started, watched and reported | `upkeep_app/jobs.py` |
| the wording and color of any status | `upkeep_app/statuses.py` |
| the updates it couldn't install: wording and commands | `upkeep_app/leftovers.py` |
| the main window: what the buttons do | `upkeep_app/window.py` |
| the main window: how it looks | `sidebar.py`, `details.py` and `theme.py` in `upkeep_app/` |
| the About, Add/Edit and password windows | `upkeep_app/dialogs.py` |
| SSH options, running commands | `upkeep_app/connection.py` |
| what's saved on this computer | `upkeep_app/storage.py` |
| folders, time limits, size limits | `upkeep_app/config.py` |
| checks on untrusted text | `upkeep_app/patterns.py` |
| how Upkeep updates itself | `upkeep.py` (download, install) and `upkeep_app/app_update.py` (asking) |

`upkeep_app/scripts.py` connects the Python and shell sides: it puts values such as the job
ID in front of a script from `upkeep_app/shell/`.

## How an update works

1. The window tests each connection, then asks for `sudo` passwords.
2. Each machine gets its own `UpdateJob` thread. This computer goes last.
3. `launch.sh` runs on the machine with `sudo` and starts `worker.sh` as a systemd job.
4. `worker.sh` installs the updates. It writes a log, a list of what it left behind, and
   finally a result file with words such as `ok held reboot`.
5. The thread keeps running `status.sh` over new SSH connections until there is a result.
   The log's `=== 3 of 9: ... ===` headings show the progress, and `statuses.py` turns the
   words into the status you see.

The update belongs to the machine, not to the connection. That's why a dropped connection or
closing the app can't stop it.

## Rules

Upkeep runs commands as root on people's machines, so being correct and safe comes before
new features.

- Passwords only go to `sudo`'s input. Never put them in arguments, logs, files or settings.
- Never show a result as a success unless it was confirmed. Show unknown as unknown.
- Don't trust anything a remote machine sends. Check it against `patterns.py` before it goes
  near a shell or a saved file, and quote every value put into a script.
- Keep refusing unknown SSH host keys.
- Use root only where it's needed. Run anything that touches a user's own files, such as their
  Flatpaks, as that user.
- Job threads never touch the window. They send signals.
- `upkeep.py` must work without `upkeep_app/` beside it, and keep `__version__` and
  `__changes__` as plain strings. Versions before 1.6.0 rely on both to update themselves.

## Before you send a change

- Run the tests, `python3 -m pyflakes .` and `shellcheck *.sh upkeep_app/shell/*.sh`.
- Try changes to jobs or shell scripts on a real system you can afford to break, such as a
  virtual machine. Faked commands have hidden real bugs.
- Keep personal details (names, hostnames, addresses) out of code, screenshots and commits.
