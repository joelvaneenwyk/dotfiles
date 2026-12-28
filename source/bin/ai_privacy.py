"""Install local Codex and Claude Code folder exclusions outside the Stow tree."""

import argparse
import json
import os
import stat
import sys
import tempfile
import tomllib
from pathlib import Path, PurePosixPath, PureWindowsPath

PROFILE = "mycelio-private"
LIST = ".mycelio-private/ai-folders.txt"
TEMPLATE = """# One absolute local folder per line. No quotes, globs or variables.
# Keep this file private. Apply only adds restrictions.
"""


class Refused(Exception):
    """Messages must be safe to print without revealing paths or config content."""


def local_file(home, relative):
    """Only direct, regular files in real home subdirectories are eligible."""
    path = home / relative
    if home.is_relative_to(Path(__file__).resolve().parents[2]):
        raise Refused("The home directory is inside the dotfiles checkout.")
    for item in (path.parent, path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or item.is_junction():
            raise Refused("Linked settings files and directories are unsupported.")
        if item == path and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise Refused("Expected an unlinked regular settings file.")
    for parent in path.parents:
        if (parent / ".git").exists():
            raise Refused("A local settings directory is inside a Git checkout.")
    return path


def folder(line, windows):
    """Translate literal paths without opening or walking any excluded folder."""
    cls = PureWindowsPath if windows else PurePosixPath
    p = cls(line)
    if (
        not p.is_absolute()
        or len(p.parts) < 2
        or ".." in p.parts
        or line != line.strip()
        or any(c in line for c in '*?[](){}!|"$%<>')
        or any(ord(c) < 32 for c in line)
        or (windows and (len(p.drive) != 2 or ":" in line[2:]))
        or (windows and any(part.endswith((" ", ".")) for part in p.parts))
        or (not windows and (line.startswith("//") or "\\" in line))
    ):
        raise Refused("Expected literal absolute local folders for this OS.")
    if windows:
        return str(p), "//" + p.drive[0].lower() + "/" + "/".join(p.parts[1:])
    return str(p), "/" + str(p)


def codex(text, paths):
    data = tomllib.loads(text)
    layers = [data, *data.get("profiles", {}).values()]
    if any("sandbox_mode" in layer or "sandbox_workspace_write" in layer for layer in layers):
        raise Refused("Review legacy Codex sandbox settings before using profiles.")
    if any(layer.get("windows", {}).get("sandbox") == "unelevated" for layer in layers):
        raise Refused("The unelevated Codex sandbox cannot deny reads.")
    if any(layer.get("default_permissions", PROFILE) != PROFILE for layer in layers):
        raise Refused("An existing Codex default permission profile conflicts.")

    # Dotted keys before the first table preserve comments and unrelated TOML.
    prefix = f"permissions.{PROFILE}"
    current = data.get("permissions", {}).get(PROFILE)
    lines = []
    if "default_permissions" not in data:
        lines.append(f'default_permissions = "{PROFILE}"')
    if current is None:
        lines.append(f'{prefix}.extends = ":workspace"')
        existing = {}
    else:
        existing = current["filesystem"]
        if (
            current.keys() != {"extends", "filesystem"}
            or current["extends"] != ":workspace"
            or any(v != "deny" for k, v in existing.items() if k != ":minimal")
        ):
            raise Refused("Review changes to the managed Codex profile.")

    required = {":root": "deny", ":minimal": "read", **dict.fromkeys(paths, "deny")}
    for key, access in required.items():
        if key not in existing:
            quoted = json.dumps(key, ensure_ascii=False)
            lines.append(f'{prefix}.filesystem.{quoted} = "{access}"')
        elif existing[key] != access:
            raise Refused("Conflicting Codex filesystem permission.")
    result = "".join(line + "\n" for line in lines) + text
    try:
        tomllib.loads(result)
    except tomllib.TOMLDecodeError:
        raise Refused("Existing TOML tables conflict with the Codex profile.") from None
    return result


def unique_object(items):
    result = dict(items)
    if len(result) != len(items):
        raise Refused("Duplicate JSON keys in Claude settings.")
    return result


def claude(text, paths):
    data = json.loads(text, object_pairs_hook=unique_object)
    deny = data.setdefault("permissions", {}).setdefault("deny", [])
    if not isinstance(deny, list) or not all(isinstance(item, str) for item in deny):
        raise Refused("Invalid Claude permission rules.")
    before = len(deny)
    for path in paths:
        for tool in ("Read", "Edit"):
            for suffix in ("", "/**"):
                rule = f"{tool}({path}{suffix})"
                if rule not in deny:
                    deny.append(rule)
    if len(deny) == before:
        return text
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def install(path, old, new):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(new)
        if old is None:
            # Exclusive creation, including a concurrent init.
            os.link(temp, path)
        elif path.read_bytes() == old:
            os.replace(temp, path)
        else:
            raise Refused("Settings changed during installation. Run check again.")
    finally:
        temp.unlink(missing_ok=True)


def run(action, tool):
    home = Path.home().resolve(strict=True)
    source = local_file(home, LIST)
    if action == "init":
        if not source.exists():
            install(source, None, TEMPLATE.encode())
        print(f"Edit ~/{LIST} locally, then run check and apply.")
        return 0

    if not source.exists():
        raise Refused("Run init first.")
    paths = []
    for number, line in enumerate(source.read_text(encoding="utf-8-sig").split("\n"), 1):
        if line.strip() and not line.lstrip().startswith("#"):
            try:
                literal, pattern = folder(line, os.name == "nt")
                # Claude can show rule text to the model. Omit the home prefix.
                if Path(literal).is_relative_to(home) and Path(literal) != home:
                    pattern = "~/" + Path(literal).relative_to(home).as_posix()
                paths.append((literal, pattern))
            except Refused as exc:
                raise Refused(f"Invalid entry on line {number}. {exc}") from None
    if not paths:
        raise Refused("Add at least one folder to the local list.")
    paths.append((str(source.parent), "~/.mycelio-private"))

    # Validate both configurations before writing either one.
    changes = []
    for name, env, relative, transform, index, empty in (
        ("codex", "CODEX_HOME", ".codex/config.toml", codex, 0, ""),
        ("claude", "CLAUDE_CONFIG_DIR", ".claude/settings.json", claude, 1, "{}"),
    ):
        if tool not in ("both", name):
            continue
        target = local_file(home, relative)
        if os.environ.get(env) and Path(os.environ[env]) != target.parent:
            raise Refused(f"Custom {env} is unsupported.")
        old = target.read_bytes() if target.exists() else None
        text = old.decode("utf-8") if old is not None else empty
        new = transform(text, [pair[index] for pair in paths]).encode("utf-8")
        if new != old:
            changes.append((target, old, new))
            print(f"{name} needs an update.")
    if changes and action == "check":
        return 1
    for change in changes:
        install(*change)
    print("Requested config entries are present. Runtime access was not tested.")
    return 0


def main():
    if not hasattr(Path, "is_junction"):
        print("Use Python 3.13 or 3.14 for these dotfiles.", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "check", "apply"))
    parser.add_argument("--tool", choices=("both", "codex", "claude"), default="both")
    args = parser.parse_args()
    try:
        return run(args.action, args.tool)
    except Refused as exc:
        print(exc, file=sys.stderr)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
        print("Check local files, formats and permissions. Run check again.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
