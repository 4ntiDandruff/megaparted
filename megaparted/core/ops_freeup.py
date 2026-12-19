"""AOMEI Free up engines: Disk Space Analyzer, SHA-256 Duplicates, Large Files, Cleaner & Mover."""

from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from megaparted.core.errors import ERR_OUT_OF_BOUNDS, ERR_TOOL_FAILED, DiskEngineError
from megaparted.core.ops_wipe import assert_safe_shred_path


@dataclass
class SpaceNode:
    """Directory or file size node inside Disk Space Analyzer tree."""

    path: str
    name: str
    size_b: int
    is_dir: bool
    files_count: int = 0
    folders_count: int = 0
    pct_parent: float = 100.0
    children: list[SpaceNode] = field(default_factory=list)


def scan_disk_space(
    root_path: str | Path,
    max_depth: int = 3,
    cancel_ev: threading.Event | None = None,
) -> SpaceNode:
    """Walk directory tree (never following symlinks) and compute % of Parent hierarchy."""
    root = Path(root_path).resolve()
    if not root.exists() or not root.is_dir():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Directory not found: {root}")

    def _walk(cur: Path, depth: int) -> SpaceNode:
        total_b = 0
        files_c = 0
        folders_c = 0
        kids: list[SpaceNode] = []
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    if cancel_ev is not None and cancel_ev.is_set():
                        break
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            folders_c += 1
                            sub = _walk(Path(entry.path), depth + 1)
                            total_b += sub.size_b
                            files_c += sub.files_count
                            folders_c += sub.folders_count
                            if depth < max_depth:
                                kids.append(sub)
                        elif entry.is_file(follow_symlinks=False):
                            sz = entry.stat(follow_symlinks=False).st_size
                            total_b += sz
                            files_c += 1
                            if depth < max_depth:
                                kids.append(SpaceNode(entry.path, entry.name, sz, False, 1, 0))
                    except OSError:
                        continue
        except OSError:
            pass
        kids.sort(key=lambda n: n.size_b, reverse=True)
        for k in kids:
            k.pct_parent = (k.size_b / total_b * 100.0) if total_b > 0 else 0.0
        return SpaceNode(
            str(cur), cur.name or str(cur), total_b, True, files_c, folders_c, 100.0, kids
        )

    return _walk(root, 0)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _iter_files(
    roots: list[str | Path],
    min_bytes: int,
    exts: set[str] | None,
    cancel_ev: threading.Event | None,
) -> list[tuple[Path, int]]:
    norm_exts = (
        {e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts} if exts else None
    )
    found: list[tuple[Path, int]] = []
    for raw in roots:
        base = Path(raw)
        if not base.is_dir():
            continue
        for dirpath, _dirnames, filenames in os.walk(base, followlinks=False):
            if cancel_ev is not None and cancel_ev.is_set():
                return found
            for fn in filenames:
                p = Path(dirpath) / fn
                if norm_exts and p.suffix.lower() not in norm_exts:
                    continue
                try:
                    if p.is_symlink():
                        continue
                    sz = p.stat(follow_symlinks=False).st_size
                    if sz >= min_bytes:
                        found.append((p, sz))
                except OSError:
                    continue
    return found


def find_duplicate_files(
    roots: list[str | Path],
    min_bytes: int = 1024,
    exts: set[str] | None = None,
    cancel_ev: threading.Event | None = None,
) -> list[list[Path]]:
    """Find exact duplicate files across roots using size pre-filter + SHA-256 verification."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path, sz in _iter_files(roots, min_bytes, exts, cancel_ev):
        by_size[sz].append(path)

    groups: list[list[Path]] = []
    for candidates in by_size.values():
        if len(candidates) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for p in candidates:
            if cancel_ev is not None and cancel_ev.is_set():
                return groups
            try:
                by_hash[_sha256_file(p)].append(p)
            except OSError:
                continue
        for g in by_hash.values():
            if len(g) >= 2:
                groups.append(sorted(g))
    groups.sort(
        key=lambda g: g[0].stat().st_size * len(g) if g[0].exists() else 0, reverse=True
    )
    return groups


def find_large_files(
    roots: list[str | Path],
    min_bytes: int = 10 * 1024 * 1024,
    exts: set[str] | None = None,
    cancel_ev: threading.Event | None = None,
    limit: int = 200,
) -> list[tuple[Path, int]]:
    """Find largest files >= min_bytes sorted descending by size."""
    found = _iter_files(roots, min_bytes, exts, cancel_ev)
    found.sort(key=lambda item: item[1], reverse=True)
    return found[:limit]


def _dir_stats(path: Path) -> tuple[int, int]:
    sz, cnt = 0, 0
    if not path.is_dir():
        return 0, 0
    for dp, _dn, fns in os.walk(path, followlinks=False):
        for fn in fns:
            p = Path(dp) / fn
            try:
                if not p.is_symlink():
                    sz += p.stat(follow_symlinks=False).st_size
                    cnt += 1
            except OSError:
                continue
    return sz, cnt


def scan_pc_junk(home_dir: Path | None = None) -> list[dict[str, object]]:
    """Scan safe Linux user caches & trash directories for PC Cleaner."""
    home = home_dir or Path.home()
    candidates = [
        ("thumbnails", "Thumbnail Cache", home / ".cache/thumbnails"),
        ("pip_cache", "Python pip Cache", home / ".cache/pip"),
        ("chrome_cache", "Chrome HTTP Cache", home / ".cache/google-chrome/Default/Cache"),
        ("trash", "User Trash", home / ".local/share/Trash/files"),
        ("ruff_cache", "Ruff / Pytest Cache", home / ".cache/ruff"),
    ]
    out: list[dict[str, object]] = []
    for cid, label, path in candidates:
        if path.is_dir():
            sz, cnt = _dir_stats(path)
            out.append({"id": cid, "label": label, "path": str(path), "size_b": sz, "files": cnt})
    return out


def clean_pc_junk(paths: list[str | Path]) -> tuple[int, int]:
    """Delete files inside safe user cache paths; blocks all critical OS system roots."""
    deleted, freed = 0, 0
    for raw in paths:
        safe = assert_safe_shred_path(raw)
        if not safe.exists():
            continue
        if safe.is_file() or safe.is_symlink():
            sz = safe.stat(follow_symlinks=False).st_size if not safe.is_symlink() else 0
            safe.unlink(missing_ok=True)
            deleted += 1
            freed += sz
            continue
        for child in sorted(safe.rglob("*"), reverse=True):
            assert_safe_shred_path(child)
            try:
                if child.is_file() or child.is_symlink():
                    sz = 0 if child.is_symlink() else child.stat(follow_symlinks=False).st_size
                    child.unlink(missing_ok=True)
                    deleted += 1
                    freed += sz
                elif child.is_dir():
                    child.rmdir()
            except OSError:
                continue
    return deleted, freed


def move_folder_with_symlink(src: str | Path, dst_parent: str | Path) -> Path:
    """Safely move a folder to another drive & create transparent symlink (rollback on error)."""
    if not str(src).strip() or not str(dst_parent).strip():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Source and destination paths are required.")
    src_p = assert_safe_shred_path(src)
    dst_dir = Path(str(dst_parent).strip()).resolve()
    if not src_p.is_dir() or src_p.is_symlink():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Source must be a real directory: {src_p}")
    if not dst_dir.is_dir():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Destination folder does not exist: {dst_dir}")
    target = dst_dir / src_p.name
    if target.exists():
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, f"Destination already exists: {target}")
    if target == src_p or src_p in target.parents:
        raise DiskEngineError(ERR_OUT_OF_BOUNDS, "Cannot move a folder into itself.")

    try:
        shutil.copytree(src_p, target, symlinks=True)
    except OSError as exc:
        with contextlib.suppress(OSError):
            if target.exists():
                shutil.rmtree(target)
        raise DiskEngineError(
            ERR_TOOL_FAILED, f"Folder copy failed (rolled back): {exc}"
        ) from exc

    backup_tmp = src_p.with_name(f".{src_p.name}.megaparted-bak-{os.getpid()}")
    renamed = False
    try:
        src_p.rename(backup_tmp)
        renamed = True
        src_p.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        if renamed and backup_tmp.exists() and not src_p.exists():
            with contextlib.suppress(OSError):
                backup_tmp.rename(src_p)
        with contextlib.suppress(OSError):
            if target.exists():
                shutil.rmtree(target)
        raise DiskEngineError(
            ERR_TOOL_FAILED, f"Symlink swap failed (source restored): {exc}"
        ) from exc
    with contextlib.suppress(OSError):
        shutil.rmtree(backup_tmp)
    return target
