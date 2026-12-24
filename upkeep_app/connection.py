"""Runs commands on this computer or, over SSH, on another one."""
import re
import shlex
import subprocess
import threading
from typing import NamedTuple

from . import config
from .patterns import SIGN_IN_LINK

LOST = (255, -9)  # exit codes that mean the connection dropped or timed out


class Result(NamedTuple):
    code: int
    out: bytes
    err: str


def command_for(host, script):
    """The command that runs a bash script on a machine."""
    if host.is_local:
        return ["bash", "-c", script]
    return [
        "ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
        "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3",
        "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no",
        "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes",
        # Always a fresh, plain connection, whatever the user's ssh config sets.
        "-o", "ControlPath=none", "-o", "RemoteCommand=none",
        "--", host.target, "bash -c " + shlex.quote(script),
    ]


def run_script(host, script, on_url=None, timeout=300):
    """Run a script as the login user."""
    return run(command_for(host, script), on_url=on_url, timeout=timeout)


def run_as_root(host, script, password, on_url=None):
    """Run a script with sudo. The password goes only to sudo's input."""
    script = "sudo -k -S -p '' bash -c " + shlex.quote(script)
    return run(command_for(host, script), password + "\n", on_url)


def run(cmd, stdin_text=None, on_url=None, timeout=600):
    """Run a command and collect its output.

    Tailscale SSH can print a sign-in link and wait; `on_url` is called with it.
    """
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    errors = []

    def read_errors():
        for raw in iter(lambda: proc.stderr.readline(4096), b""):
            line = raw.decode(errors="replace")
            if len(errors) < 200:
                errors.append(line)
            link = SIGN_IN_LINK.search(line)
            if link and on_url:
                on_url(link.group(0))

    reader = threading.Thread(target=read_errors, daemon=True)
    reader.start()
    killer = threading.Timer(timeout, proc.kill)
    killer.start()
    try:
        try:
            if stdin_text is not None:
                proc.stdin.write(stdin_text.encode())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        out = proc.stdout.read(config.MAX_OUTPUT)
        if len(out) == config.MAX_OUTPUT:
            proc.kill()
        proc.wait()
        reader.join(timeout=5)
    finally:
        killer.cancel()
    return Result(proc.returncode, out, "".join(errors))


def split_state(out):
    """Split output into its @@ line and the rest, skipping login-script chatter."""
    found = re.search(rb"^@@([^\n]*)\n?", out, re.M)
    if not found:
        return None, b""
    return found.group(1).decode(errors="replace"), out[found.end():]
