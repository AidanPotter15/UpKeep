"""What valid values look like. Check anything from a remote machine or a saved file
against these before it goes near a shell."""
import re

JOB_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")
TARGET = re.compile(r"(?!-)[\w.-]+(@(?!-)[\w.:-]+)?")
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
SIGN_IN_LINK = re.compile(r"https://login\.tailscale\.com/a/[A-Za-z0-9]+")
STEP = re.compile(r"^=== (\d{1,2}) of (\d{1,2}): (.{1,100}) ===$", re.M)  # headings in worker.sh
SUDO_REFUSED = re.compile(r"(?i)authentication failed|incorrect password|"
                          r"no password was provided|authentication required")
# Terminal color codes and other control characters, except tab and newline.
CONTROL = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b\n]*(?:\x07|\x1b\\)?|"
                     r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
