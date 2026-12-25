"""Offline publisher. Only a pointer swap can turn a prepared release into a commit.

Each successful swap is followed by a durable, independent manifest receipt. The
locked reader can finish a swap interrupted before receipt creation only while
the exact installed pointer is still present. Ambiguous history requires review.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

from .ir_validator import validate_record_dir

if os.name == "nt":
    import msvcrt
else:
    import fcntl

MANIFEST_SCHEMA = "vw-toolchain-publication-manifest-v1"
_RUN_ID_RE = re.compile(r"^run_[A-Za-z0-9_]+$")

REQUIRED_MANIFEST_FILES: frozenset[str] = frozenset({
    "record.json",
    "report.json",
    "buffers/position.f32",
    "buffers/normal.f32",
    "buffers/aCol.f32",
    "buffers/aUv.f32",
    "buffers/aSem.f32",
    "buffers/index.u32",
    "buffers/triangle_member.u32",
})


class PublicationError(RuntimeError):
    """Structured publication / rollback error."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fp:
        for chunk in iter(lambda: fp.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fsync_write_bytes(target: Path, data: bytes) -> None:
    with target.open("xb") as fp:
        fp.write(data)
        fp.flush()
        os.fsync(fp.fileno())


def _fsync_dir(directory: Path) -> None:
    if os.name == "nt":
        return
    fd = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _reject_json_constant(const: str) -> None:
    raise PublicationError("CORRUPT_MANIFEST", f"Non-finite JSON constant in manifest: {const}")


@contextlib.contextmanager
def _publish_lock(pub_root: Path):
    pub_root.mkdir(parents=True, exist_ok=True)
    lock_path = pub_root / ".publish.lock"
    with lock_path.open("a+b") as fp:
        if os.name == "nt":
            fp.seek(0)
            if fp.tell() == 0 and lock_path.stat().st_size == 0:
                fp.write(b"\0")
                fp.flush()
            fp.seek(0)
            msvcrt.locking(fp.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                fp.seek(0)
                msvcrt.locking(fp.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fp.fileno(), fcntl.LOCK_UN)


def new_run_id() -> str:
    return f"run_{os.getpid()}_{uuid.uuid4().hex[:12]}"


def _check_run(run_id: str) -> None:
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise PublicationError("INVALID_RUN_ID", f"Malformed run_id: {run_id!r}")


def create_staging_dir(pub_root: Path, run_id: str) -> Path:
    _check_run(run_id)
    staging_dir = pub_root / "staging" / run_id
    if staging_dir.parent.is_symlink():
        raise PublicationError("INVALID_STAGING", "Linked staging root")
    try:
        staging_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise PublicationError("RUN_ID_EXISTS", run_id) from exc
    return staging_dir


def _check_staging(pub_root: Path, run_id: str, staging_dir: Path) -> None:
    expected = pub_root / "staging" / run_id
    if (staging_dir.absolute() != expected.absolute() or expected.parent.is_symlink()
            or staging_dir.is_symlink() or not staging_dir.is_dir()):
        raise PublicationError("INVALID_STAGING", f"Expected own staging directory {expected}")


def _encode(obj: Any) -> bytes:
    return json.dumps(obj, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise PublicationError("CORRUPT_MANIFEST", "Duplicate JSON key")
    return obj


def _load(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise PublicationError("CORRUPT_MANIFEST", f"Missing or linked {path.name}")
    obj = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_json_constant,
                     object_pairs_hook=_unique_keys)
    if not isinstance(obj, dict):
        raise PublicationError("CORRUPT_MANIFEST", f"Expected object in {path.name}")
    return obj


def _match(actual: Any, expected: Any, label: str) -> None:
    # JSON comparison distinguishes bool, int and float, including nested fields.
    if _encode(actual) != _encode(expected):
        raise PublicationError("IDENTITY_MISMATCH", label)


def _inventory(directory: Path) -> dict[str, Any]:
    files = {}
    if directory.is_symlink() or not directory.is_dir():
        raise PublicationError("MISSING_RELEASE_DIR", str(directory))
    for path in directory.rglob("*"):
        rel = path.relative_to(directory).as_posix()
        if not path.is_symlink() and rel == "buffers" and path.is_dir():
            continue
        if (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
                or rel not in REQUIRED_MANIFEST_FILES):
            raise PublicationError("INVALID_RELEASE_FILE", rel)
        files[rel] = {"bytes": path.stat().st_size, "sha256": _sha256_file(path)}
    return files


def _name(rev: int, run: str) -> str:
    _check_run(run)
    if type(rev) is not int or rev < 1:
        raise PublicationError("INVALID_REVISION", f"Invalid publication_revision: {rev!r}")
    return f"rev_{rev:06d}_{run}"


def _check_header(m: dict[str, Any]) -> str:
    if m.get("schema") != MANIFEST_SCHEMA:
        raise PublicationError("CORRUPT_MANIFEST", "Invalid schema")
    name = _name(m.get("publication_revision"), m.get("run_id"))
    if m.get("release_relpath") != f"releases/{name}":
        raise PublicationError("VERSION_DIR_MISMATCH", name)
    if not isinstance(m.get("files"), dict) or set(m["files"]) != REQUIRED_MANIFEST_FILES:
        raise PublicationError("INCOMPLETE_MANIFEST", "Expected exactly nine files")
    return name


def _publication(rev, run, previous):
    return {
        "status": "STAGED_FOR_ATOMIC_COMMIT",
        "publication_revision": rev,
        "previous_revision": previous.get("publication_revision"),
        "previous_release_relpath": previous.get("release_relpath"),
        "release_relpath": f"releases/{_name(rev, run)}",
        "run_id": run,
    }


def _bind(directory: Path, publication: dict[str, Any], report: dict[str, Any] | None = None):
    """Validate a new candidate or independently reconstruct an installed manifest."""
    files = _inventory(directory)
    if REQUIRED_MANIFEST_FILES - {"report.json"} - files.keys():
        raise PublicationError("INCOMPLETE_STAGING", "Missing record or buffers")
    record = _load(directory / "record.json")
    for key, meta in record["buffers"].items():
        suffix = "u32" if key in ("index", "triangle_member") else "f32"
        _match(meta["path"], f"buffers/{key}.{suffix}", key)
    _, buffers, summary = validate_record_dir(
        directory, record_override=record, repo_root=Path(__file__).resolve().parents[2],
        verify_generator=True,
    )
    if summary["generator_binding"]["verified"] is not True:
        raise PublicationError("UNVERIFIED_RECORD", "Missing generator binding")

    target = {k: record[k] for k in ("building_id", "seed", "scene_revision", "world_id", "block", "archetype")}
    target["count"] = record["district_count"]
    binary = {key: files[meta["path"]] for key, meta in record["buffers"].items()}
    for key, meta in binary.items():
        _match(meta, {"bytes": buffers.byte_sizes[key], "sha256": buffers.digests[key]}, key)
    identity = {
        "run_id": publication["run_id"],
        "record_bytes": files["record.json"]["bytes"],
        "record_sha256": files["record.json"]["sha256"],
        "source_bundle_sha256": record["source_bundle_sha256"],
    }

    path = directory / "report.json"
    if report is not None:
        # The direct API allows a minimal target, but never fill in a missing
        # caller-supplied record digest, source bundle or primary target.
        for key in ("building_id", "seed", "scene_revision"):
            _match(report["target"][key], target[key], key)
        for key in ("record_sha256", "source_bundle_sha256"):
            _match(report[key], identity[key], key)
        disk = {**identity, "binary_buffers": binary, **report,
                "target": {**target, **report["target"]}, "publication": publication}
        if path.exists():
            raise PublicationError("INVALID_STAGING", "Pre-existing report.json")
        _fsync_write_bytes(path, _encode(disk))
        files["report.json"] = {"bytes": path.stat().st_size, "sha256": _sha256_file(path)}

    disk = _load(path)
    _match(disk.get("target"), target, "target")
    for key, expected in {**identity, "binary_buffers": binary, "publication": publication}.items():
        _match(disk.get(key), expected, key)
    for stage in disk.get("stages", []):
        if stage["stage"] == "building_capture_and_bake":
            _match(stage["output_sha256"], identity["record_sha256"], "capture")
            _match(stage["record_bytes"], identity["record_bytes"], "capture bytes")
            _match(stage["source_bundle_sha256"], identity["source_bundle_sha256"], "capture source")
            _match(stage["buffers"], binary, "capture buffers")
        if stage["stage"] == "ir_and_binary_validation":
            _match(stage["input_sha256"], identity["record_sha256"], "validation input")
            _match(stage["generator_binding"], summary["generator_binding"], "generator binding")
    return {
        "schema": MANIFEST_SCHEMA,
        **{k: v for k, v in publication.items() if k != "status"},
        **target, **identity,
        "files": files,
        "release_total_bytes": sum(entry["bytes"] for entry in files.values()),
    }


def _verify(pub_root: Path, manifest: dict[str, Any]) -> None:
    name = _check_header(manifest)
    publication = _publication(manifest["publication_revision"], manifest["run_id"], {
        "publication_revision": manifest["previous_revision"],
        "release_relpath": manifest["previous_release_relpath"],
    })
    actual = _bind(pub_root / "releases" / name, publication)
    _match(manifest, actual, "manifest vs release")


_INVALID = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError,
            ArithmeticError, RecursionError, RuntimeError, subprocess.SubprocessError)


def _finish(pub_root: Path, pending: Path) -> None:
    # Durably install the pointer before recording the independent receipt.
    _fsync_dir(pub_root)
    committed = pending.with_suffix(".json")
    if committed.exists():
        raise PublicationError("DUPLICATE_RECEIPT", committed.name)
    os.replace(pending, committed)
    _fsync_dir(committed.parent)


def _history(pub_root: Path):
    """Read the receipt chain under lock. Never infer commitment from a release."""
    journal = pub_root / ".commits"
    releases = pub_root / "releases"
    current = pub_root / "current.json"
    if journal.is_symlink() or releases.is_symlink() or current.is_symlink():
        raise PublicationError("INVALID_ROOT", "Linked publication path")
    dirs = {p.name for p in releases.iterdir()} if releases.exists() else set()
    receipts, seen, runs = [], set(), set()
    for entry in journal.iterdir() if journal.exists() else ():
        if entry.is_symlink() or not entry.is_file() or entry.suffix not in (".pending", ".json"):
            raise PublicationError("INVALID_JOURNAL", entry.name)
        manifest = _load(entry)
        name = _check_header(manifest)
        digest = hashlib.sha256(_encode(manifest)).hexdigest()
        if (entry.stem != f"{name}.{digest}" or entry.read_bytes() != _encode(manifest)
                or name in seen or manifest["run_id"] in runs):
            raise PublicationError("INVALID_RECEIPT", entry.name)
        seen.add(name)
        runs.add(manifest["run_id"])
        if entry.suffix == ".pending":
            # The rename source survived: this swap did NOT happen. Retain
            # its files for inspection, including interrupted first publishes.
            tmp = pub_root / f".current.{entry.stem}.tmp"
            if tmp.is_symlink():
                raise PublicationError("INVALID_JOURNAL", tmp.name)
            if tmp.exists():
                if tmp.read_bytes() != _encode(manifest):
                    raise PublicationError("INVALID_JOURNAL", tmp.name)
                continue
            # Crash immediately after replace: only the actual installed
            # pointer can witness the commit. Lost pointer => manual review.
            if not current.is_file() or current.read_bytes() != _encode(manifest):
                raise PublicationError("COMMIT_UNCERTAIN", f"Manual review required for {name}")
        if name not in dirs:
            raise PublicationError("MISSING_RELEASE_DIR", name)
        receipts.append((manifest, entry))

    if dirs - seen:
        raise PublicationError("UNPROVEN_HISTORY", "Unjournaled releases require manual review")
    previous = {}
    for manifest, entry in sorted(receipts, key=lambda item: item[0]["publication_revision"]):
        if previous.get("publication_revision", 0) >= manifest["publication_revision"]:
            raise PublicationError("DUPLICATE_REVISION", entry.name)
        _match(manifest["previous_revision"], previous.get("publication_revision"), "previous revision")
        _match(manifest["previous_release_relpath"], previous.get("release_relpath"), "previous release")
        previous = manifest
    if previous:
        _verify(pub_root, previous)
        if entry.suffix == ".pending":
            _finish(pub_root, entry)
    return previous, runs


def _read_locked(pub_root: Path):
    latest, runs = {}, set()
    try:
        latest, runs = _history(pub_root)
        path = pub_root / "current.json"
        if not latest and not path.exists() and not runs:
            return {"status": "NONE", "manifest": None, "reason": "no publication yet"}, runs
        if not latest:
            raise PublicationError("NO_COMMIT_PROOF", "Manual review required, no confirmed commit")
        raw = _load(path)
        _check_header(raw)
        if path.read_bytes() != _encode(latest):
            raise PublicationError("STALE_OR_CHANGED_POINTER", "Pointer differs from latest commit receipt")
        return {"status": "VALID", "manifest": latest, "reason": None}, runs
    except _INVALID as exc:
        return {
            "status": "UNKNOWN", "manifest": None, "reason": str(exc),
            "recoverable_latest_revision": latest.get("publication_revision"),
            "recoverable_release_relpath": latest.get("release_relpath"),
        }, runs


def read_current_publication(pub_root: Path) -> dict[str, Any]:
    """Verify the committed head and finish a witnessed interrupted swap under lock."""
    with _publish_lock(pub_root):
        return _read_locked(pub_root)[0]


def recover_latest_valid_publication(pub_root: Path) -> dict[str, Any]:
    """Restore only the latest proven commit. Never fall back past damaged history."""
    with _publish_lock(pub_root):
        try:
            latest, _ = _history(pub_root)
            if not latest:
                raise PublicationError("NO_RECOVERABLE_RELEASE", "No confirmed receipt. Manual review required")
            data = _encode(latest)
            tmp = pub_root / f".current.recover_{uuid.uuid4().hex}.tmp"
            _fsync_write_bytes(tmp, data)
            os.replace(tmp, pub_root / "current.json")
            _fsync_dir(pub_root)
        except PublicationError:
            raise
        except _INVALID as exc:
            raise PublicationError("RECOVERY_FAILED", str(exc)) from exc
        return {
            "recovered": True,
            "publication_revision": latest["publication_revision"],
            "release_relpath": latest["release_relpath"],
            "manifest_sha256": hashlib.sha256(data).hexdigest(),
        }


def record_failed_run(
    pub_root: Path,
    run_id: str,
    report: dict[str, Any],
    *,
    staging_dir: Path | None = None,
) -> Path:
    """Save failure diagnostics without touching current.json or any prior valid release."""
    with _publish_lock(pub_root):
        _check_run(run_id)
        fail_dir = pub_root / "failed" / run_id
        fail_dir.mkdir(parents=True, exist_ok=True)
        out_path = fail_dir / "failure_report.json"
        payload = json.dumps(report, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
        _fsync_write_bytes(out_path, payload)
        _fsync_dir(fail_dir)
        if staging_dir is not None and staging_dir.exists():
            _check_staging(pub_root, run_id, staging_dir)
            shutil.rmtree(staging_dir, ignore_errors=True)
        return out_path


def commit_publication(
    pub_root: Path,
    *,
    run_id: str,
    staging_dir: Path,
    report: dict[str, Any],
    publication_revision: int | None = None,
    max_disk_bytes: int | None = None,
    inject_crash_before_pointer: bool = False,
) -> dict[str, Any]:
    """Validate first, then journal, install, swap and acknowledge under one lock."""
    _check_run(run_id)
    with _publish_lock(pub_root):
        state, runs = _read_locked(pub_root)
        if run_id in runs:
            raise PublicationError("RUN_ID_EXISTS", run_id)
        if state["status"] == "UNKNOWN":
            raise PublicationError("MISSING_OR_CORRUPT_CURRENT_MANIFEST", state["reason"])
        previous = state["manifest"] or {}
        prev_rev = previous.get("publication_revision", 0)
        rev = prev_rev + 1 if publication_revision is None else publication_revision
        name = _name(rev, run_id)
        if rev <= prev_rev:
            raise PublicationError("STALE_REVISION", f"{rev} <= {prev_rev}")
        publication = _publication(rev, run_id, previous)
        _check_staging(pub_root, run_id, staging_dir)
        releases = pub_root / "releases"
        release = releases / name
        journal = pub_root / ".commits"
        current = pub_root / "current.json"
        if release.exists() or release.is_symlink():
            raise PublicationError("RELEASE_EXISTS", name)
        try:
            work = staging_dir / "tool_work"
            if work.exists():
                shutil.rmtree(work)
            manifest = _bind(staging_dir, publication, report)
            data = _encode(manifest)
            digest = hashlib.sha256(data).hexdigest()
            pending = journal / f"{name}.{digest}.pending"
            tmp = pub_root / f".current.{pending.stem}.tmp"
            if max_disk_bytes is not None:
                if type(max_disk_bytes) is not int or max_disk_bytes < 0:
                    raise PublicationError("INVALID_BUDGET", repr(max_disk_bytes))
                # Peak logical bytes, including retained orphans, old pointer,
                # receipts, incomplete swaps, and this release plus two manifests.
                used = sum(p.stat().st_size for base in (journal, releases)
                           for p in base.rglob("*") if p.is_file())
                used += sum(p.stat().st_size for p in pub_root.glob(".current.*.tmp"))
                if current.exists():
                    used += current.stat().st_size
                peak = used + manifest["release_total_bytes"] + 2 * len(data)
                if peak > max_disk_bytes:
                    raise PublicationError("DISK_BUDGET_EXCEEDED", f"{peak} > {max_disk_bytes}")

            for rel in manifest["files"]:
                with (staging_dir / rel).open("rb") as fp:
                    os.fsync(fp.fileno())
            _fsync_dir(staging_dir / "buffers")
            _fsync_dir(staging_dir)
            releases.mkdir(exist_ok=True)
            journal.mkdir(exist_ok=True)
            _fsync_write_bytes(tmp, data)
            _fsync_dir(pub_root)
            _fsync_write_bytes(pending, data)
            _fsync_dir(journal)
            os.replace(staging_dir, release)
            _fsync_dir(releases)
            _fsync_dir(staging_dir.parent)
            if inject_crash_before_pointer:
                raise PublicationError("INJECTED_CRASH_BEFORE_POINTER", name)
            _match(_inventory(release), manifest["files"], "release changed during publish")
            os.replace(tmp, current)
            _finish(pub_root, pending)
        except PublicationError:
            raise
        except _INVALID as exc:
            raise PublicationError("PUBLICATION_FAILED", str(exc)) from exc
        return {
            "committed": True,
            "publication_revision": rev,
            "previous_revision": publication["previous_revision"],
            "release_dir": str(release),
            "release_relpath": publication["release_relpath"],
            "current_pointer": str(current),
            "release_total_bytes": manifest["release_total_bytes"],
            "manifest_sha256": digest,
        }
