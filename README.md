# Upkeep

Update and reboot all your Linux machines from one window.

![Upkeep managing five demo systems](docs/screenshot.png)

*The systems in this screenshot are made-up examples.*

## Features

- **One click** updates this computer and every machine you can reach over SSH, including over Tailscale.
- **Survives dropped connections.** Updates run on each machine as a systemd job. If the network drops, or you close the app, Upkeep reconnects and reads the real result.
- **Honest status.** It tells you when a reboot is needed, when something failed, and which updates it couldn't install.
- **Remote reboot** that waits for the machine to come back and lists any services that failed to start.
- **Live log** for each system, with an option to save no log files.
- **Follows your theme**, light or dark.
- **Built-in updates** for Upkeep itself.

## Requirements

On the computer running Upkeep:

- Debian, Ubuntu, Kubuntu or another apt-based distro with systemd and a desktop
- Python 3, PyQt6 and an SSH client

On each machine you want to manage:

- An apt-based distro with systemd
- SSH access using a key or Tailscale SSH (password logins aren't supported)
- A user that can use `sudo`

## Install

```bash
sudo apt install git openssh-client
git clone https://github.com/AidanPotter15/UpKeep.git
cd UpKeep
./install.sh
```

Run the installer as your normal user. It asks for `sudo` only if PyQt6 is missing.
Then open **Upkeep** from your app menu.

## Set up a remote machine

1. Make sure you can log in without an SSH password. With a regular SSH server:

   ```bash
   ssh-keygen -t ed25519          # skip if you already have a key
   ssh-copy-id user@hostname
   ```

2. Connect once from a terminal and check the host key before you accept it:

   ```bash
   ssh user@hostname
   ```

3. In Upkeep, click **Add system** and enter a name and `user@hostname`.

Names from your `~/.ssh/config` work too, which is how to use a different port or key.

The system should show **Connected**. If it doesn't, select it and read the technical log.

## Use

Your systems are on the left. Pick one to see its status and what it needs.

- **Update all** updates every connected system. This computer goes last.
- **Update** and **Restart** act on the selected system. Restart your own computer from its
  usual menu.
- **Try again** appears when a system can't be reached or its result is unknown.
- **Technical log** shows everything the update printed. It opens by itself when something
  goes wrong.
- The **⋯** menu next to a system's buttons has Edit and Remove. The one on the left has
  Check connections, Save logs and About.

Enter each system's `sudo` password when asked. If several share one, tick the box to send
the first password to the blank fields. If a system doesn't ask for a `sudo` password, leave
it blank and leave the box unticked.

To launch Upkeep from a hotkey or a Stream Deck button, run `~/.local/bin/upkeep`
(use the full path, such as `/home/you/.local/bin/upkeep`, if `~` isn't expanded).

### Statuses

| Status | Meaning |
| --- | --- |
| Connected | SSH login works |
| Can't connect | SSH login failed; the log says why |
| Updating | The job is running, and which step it's on |
| Up to date | Finished, and Upkeep found nothing left to install |
| Restart needed | Finished; the machine asks for a restart |
| Updates need you | Finished, but Upkeep couldn't install some. It lists them, with the command to use |
| Updated with warnings | A cleanup, snap or Flatpak step failed, or Upkeep couldn't check what was left |
| Not fully updated | A package source didn't refresh |
| Update failed | Read the log |
| Wrong password | `sudo` refused it; nothing was changed |
| Not restarted | Something is installing packages; try again later |
| Back online | The machine restarted; any services that failed to start are listed in the log |
| Unknown | Contact was lost; press **Try again** |

## What an update does

1. Finishes any interrupted package installs
2. Refreshes the package lists
3. Upgrades apt packages, keeping your existing configuration files
4. Removes unused packages (`apt-get autoremove`)
5. Refreshes snaps and Flatpaks, if installed. That includes Flatpaks that belong to one user,
   for every user on the machine. Those are updated as that user, never as root.
6. Checks that the package system is healthy
7. Lists updates it didn't install:
   - packages, snaps and Flatpaks that are on hold, blocked or still waiting
   - firmware updates, on physical machines with `fwupd`. Upkeep never installs firmware.
   - Ubuntu updates being rolled out in stages. These arrive by themselves, so they are only
     in the log and don't change the status.

It does not upgrade your distro release, container images or software installed other ways,
and it can't see updates for KDE Store add-ons such as themes and widgets.
Package upgrades can restart services, so pick a quiet time.

## Security

Upkeep runs commands as root on your machines. Please read the code before you trust it.

- **Passwords** are sent to `sudo` through SSH and are never written to disk. A machine you
  send a password to can see it, so only reuse passwords across machines you trust.
- **Host keys** must already be known. Upkeep refuses unknown or changed keys.
- **Tailscale sign-ins** open in your browser only after you approve them.
- **Logs** are kept in `~/.local/state/upkeep` and can be read only by you. On each managed
  machine, job files are kept in `/var/lib/upkeep` and removed by a later update once they
  are over 30 days old.
- **Turning logs off:** untick **Save logs** in the ⋯ menu and Upkeep writes no log files on this computer,
  and empties each job's log and list on the managed machine after showing it to you. Logs from
  earlier runs stay on managed machines until they age out. Your system's own `sudo`, SSH
  and apt logs are not affected.
- **Self-update:** at startup Upkeep checks this repository on GitHub. It installs a new
  version only when you confirm. Downloads use HTTPS but **are not signed**, so you are
  trusting whoever can push to this repository. If you'd rather not, update by hand after
  reading the changes.

## Update Upkeep

Open **About**, then **Check for updates**. Or, from your cloned folder:

```bash
git pull && ./install.sh
```

## Uninstall

```bash
./uninstall.sh
```

Your settings (`~/.config/upkeep`) and logs are kept; delete those folders if you don't want
them. Each managed machine keeps `/var/lib/upkeep`, which you can remove with `sudo rm -r`.

## Feedback

Found a bug or have an idea? Open an issue on this repository. To read or change the code,
start with [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Copyright (c) 2026 PotterPlaysGames.
