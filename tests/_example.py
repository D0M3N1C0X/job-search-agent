"""The bundled demo profile, copied into a test's workspace.

Only the tracked files are copied. A local `jsa` run on the demo leaves a
database, a fetch cache and generated documents beside them; copied along,
they made the command tests count a previous run's jobs and slowed the suite
from about one second to seven.
"""

import shutil
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parent.parent / "profile.example"
LOCAL_STATE = shutil.ignore_patterns("*.db", "*.db-*", ".cache", "output", "inbox")


def copy_example(dest: Path, source: Path = EXAMPLE) -> Path:
    shutil.copytree(source, dest, ignore=LOCAL_STATE)
    return dest
