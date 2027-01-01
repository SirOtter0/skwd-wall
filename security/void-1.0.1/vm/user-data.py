"""Seed or check one user's Skwd data around an upgrade or rollback in the disposable guest.

Layout "default" uses Skwd's usual directories. Layout "custom" moves all four: the configuration, data and
state through the environment, and the cache through Skwd's own settings."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

phase, home, media, layout = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
shell = dict(os.environ, HOME=str(home))  # What a terminal outside the session's environment would have.
os.umask(0o077)
runtime = home / "run"
runtime.mkdir(exist_ok=True)
os.environ.update(HOME=str(home), XDG_RUNTIME_DIR=str(runtime))
for variable, name in (("XDG_CONFIG_HOME", ".config"), ("XDG_CACHE_HOME", ".cache"),
                       ("XDG_DATA_HOME", ".local/share"), ("XDG_STATE_HOME", ".local/state")):
    os.environ[variable] = str(home / name)
config = home / ".config/skwd-wall-v2/config.json"
cache = home / ".cache/skwd-wall-v2"
state = home / ".local/state/skwd-wall-v2"
database = home / ".local/share/skwd-wall-v2/wall.sqlite"
if layout == "custom":
    config, cache = home / "settings/skwd/config.json", home / "fast disk/skwd cache"
    state, database = home / "records/skwd", home / "share/skwd-wall-v2/wall.sqlite"
    os.environ.update(SKWD_WALL_V2_CONFIG=str(config.parent), SKWD_WALL_V2_STATE=str(state),
                      XDG_DATA_HOME=str(home / "share"))
picture = {"path": str(home / "Pictures/synthetic.png"), "we_id": ""}
RECORDS = {
    "history.json": {"DP-1": {"entries": [{"ty": "static", **picture, "mute": True, "volume": 100}], "pos": 0}},
    "monitors.json": {"Lab @ DP-1": {"connector": "DP-1", "monitor": "Lab @ DP-1", "make": "Lab", "model": "One",
                                     "portrait": False, "width": 1920, "height": 1080,
                                     "wallpaper": {"type": "static", **picture}}},
}
SETTING = 1234
SETTINGS = {
    "paths": {"wallpaper": str(home / "Pictures")},
    "transition": {"durationMs": SETTING},
    "filterBar": {"last": {"sort": "name", "kind": "static", "folder": "", "color": 4}},
    "components": {"wallpaperSelector": {"lastAppliedKey": "static:synthetic.png"}},
}
if layout == "custom":
    SETTINGS["paths"]["cache"] = "~/" + str(cache.relative_to(home))
reference = home / "reference.json"
# Backup and restore must work from a console that knows nothing about the session.
console = dict(shell, HOME="/nonexistent") if layout == "custom" else shell
helper = [sys.executable, str(media / "skwd-data.py")]


def helm(*args):
    return subprocess.run(("skwd-helm", *args), capture_output=True, text=True, timeout=25)


def with_daemon(action):
    log = home / f"daemon-{phase}.log"
    with log.open("wb") as stream:
        daemon = subprocess.Popen(["skwd-walld"], stdout=stream, stderr=stream)
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                result = helm("list", "--json")
                if result.returncode == 0 and "synthetic.png" in result.stdout:
                    return action()
                if daemon.poll() is not None:
                    raise RuntimeError("Deck exited early")
                time.sleep(0.3)
            raise RuntimeError(f"No catalogue: {result.stdout} {result.stderr}")
        finally:
            daemon.terminate()
            daemon.wait(timeout=15)
            print(log.read_text(errors="replace")[-6000:], flush=True)
            print(f"Deck stop status {daemon.returncode}", flush=True)


def favourites():
    result = helm("list", "--json", "--favourites")
    assert result.returncode == 0, result.stderr
    return result.stdout


def schema_version():
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        return connection.execute("PRAGMA user_version").fetchone()[0]


def check_settings():
    document = json.loads(config.read_text())
    for name in ("transition", "filterBar", "components", "paths"):  # The picker, which moves some, did not run.
        for key, value in SETTINGS[name].items():
            found = document[name][key]
            assert (found.items() >= value.items() if isinstance(value, dict) else found == value), (name, document)


def exact():
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (config, *(cache / name for name in RECORDS))}


if phase == "seed":
    library = home / "Pictures"
    library.mkdir()
    (library / "synthetic.png").write_bytes((media / "fixtures/synthetic.png").read_bytes())
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps(SETTINGS))

    def action():
        result = helm("favourite", "static:synthetic.png")
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert "synthetic.png" in favourites()

    with_daemon(action)
    for name, content in RECORDS.items():
        (cache / name).write_text(json.dumps(content))
    assert schema_version() == 4
    print("PASS previous release created a favourite, a setting and cache records", flush=True)
elif phase == "backup":
    # The documented command, from a shell that does not know the session's directories, while Deck runs.
    log = (home / "daemon-backup.log").open("wb")
    daemon = subprocess.Popen(["skwd-walld"], stdout=log, stderr=log)
    while helm("list", "--json").returncode:
        assert daemon.poll() is None
        time.sleep(0.3)
    (home / "backups").mkdir()
    subprocess.run([*helper, "backup", str(home / "backups")], env=console, check=True)
    assert daemon.wait(timeout=5) is not None
    reference.write_text(json.dumps(exact()))
    print("PASS backup taken with the documented helper", flush=True)
elif phase == "restore":
    archive, = (home / "backups").iterdir()
    subprocess.run([*helper, "restore", str(archive)], env=console, check=True)
    assert exact() == json.loads(reference.read_text())
    assert not state.exists(), "records of the newer version must be set aside"
    print("PASS restore returned the exact settings and records to their directories", flush=True)
elif phase in ("upgraded", "rolled-back", "restored"):
    def action():
        assert "synthetic.png" in favourites()

    with_daemon(action)
    check_settings()
    assert schema_version() == (5 if phase == "upgraded" else 4)
    for name in RECORDS:
        print(name, "cache", (cache / name).exists(), "state", (state / name).exists())
        if phase == "upgraded":
            assert not (cache / name).exists(), name
            assert "synthetic.png" in (state / name).read_text(), name
        if phase == "restored":
            assert "synthetic.png" in (cache / name).read_text(), name
    print(f"PASS {phase}: favourite, setting, database integrity and records", flush=True)
else:
    raise SystemExit(f"Unknown phase: {phase}")
