"""Set a mod aside that only works in the Minecraft client. Such a mod crashes a server during the boot.

The jar moves from the folder `mods` of the server to the folder `mods-client-only` beside `mods`.
"""

from __future__ import annotations

import re
from pathlib import Path


_EXCLUDED_MODS_FOLDER = 'mods-client-only'


def excludeCrashedMod(server_dir: Path, log_path: Path) -> str | None:
    """
    Returns:
        The file name of the jar, or null when the crash has another cause. An earlier call can have moved the jar.
    """
    mod_name = findClientOnlyMod(log_path.read_text(encoding='utf-8', errors='replace'))
    if mod_name is None:
        return None
    mod_path = server_dir / 'mods' / mod_name
    excluded_path = server_dir / _EXCLUDED_MODS_FOLDER / mod_name
    if mod_path.is_file():
        excluded_path.parent.mkdir(exist_ok=True)
        mod_path.replace(excluded_path)
    return mod_name if excluded_path.is_file() else None


def findClientOnlyMod(server_log: str) -> str | None:
    """Return the file name of the jar, or null when the log doesn't have an error of a mod that needs the client."""
    # Forge logs harmless warnings with `for invalid side SERVER` before the error
    error = server_log.partition('Caught exception from ')[2]
    if not re.search(r'for invalid side SERVER|NoClassDefFoundError: net/minecraft/client/', error):
        return None
    # Forge writes the loading states of each mod as letters. `E` is the state of a mod with an error.
    # matches:
    # `	UCE	custommainmenu{1.14.1} [Custom Main Menu] (custommainmenu-1.14.1.jar) `
    # rejects:
    # `	UCH	tasknh{0.14.6} [TaskNH] (tasknh-0.14.6.jar) `
    errored_mod = re.search(r'^\t[A-Z]*E\t.+?\] \((.+\.jar)\)\s*$', server_log, re.MULTILINE)
    return None if errored_mod is None else errored_mod[1]


def listExcludedMods(server_dir: Path) -> tuple[str, ...]:
    return tuple(sorted(path.name for path in (server_dir / _EXCLUDED_MODS_FOLDER).glob('*.jar')))
