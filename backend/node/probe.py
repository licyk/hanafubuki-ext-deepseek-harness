"""Read the actual Node.js runtime, including external installations."""

import subprocess
from pathlib import Path


def node_version(program: Path) -> str | None:
    # What the program says it is: a Node.js of the user's, or one without the marker.
    if not program.is_file():
        return None
    try:
        output = subprocess.run(
            [str(program), "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return output.stdout.strip().lstrip("v") or None
