"""Shared agent operations for CLI, Python and MCP."""

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .contract import DEFAULT_BUDGET, MAX_BYTES, MAX_TRIS, PREVIEW, Issue, decode, digest, plan, validate

HERE = Path(__file__).resolve().parent


def read(path):
    with Path(path).open("rb") as stream:
        return decode(stream.read(MAX_BYTES + 1))


def inspect_scene(raw, pointer=None):
    _, summary = validate(raw)
    if pointer is None:
        return {"ok": True, **summary, "ids": list(raw["objects"]), "mats": list(raw.get("mats", {}))}
    if pointer and not pointer.startswith("/"):
        raise Issue("pointer", "use um caminho JSON Pointer, ex. /objects/base")
    value = raw
    try:
        for key in pointer.split("/")[1:]:
            key = key.replace("~1", "/").replace("~0", "~")
            if isinstance(value, list) and key.isdigit():
                value = value[int(key)]
            else:
                value = value[key]
    except (IndexError, KeyError, TypeError, ValueError) as err:
        raise Issue("pointer", "caminho inexistente", pointer) from err
    return {"ok": True, "rev": summary["rev"], "value": value}


def merge(base, delta):
    """RFC 7396. Arrays replace, null removes, maps merge recursively."""
    if not isinstance(delta, dict):
        return copy.deepcopy(delta)
    result = dict(base) if isinstance(base, dict) else {}
    for key, value in delta.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = merge(result.get(key), value)
    return result


@contextmanager
def locked(directory):
    """Serialize revisions and cache publications between local processes."""
    directory.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        import fcntl
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)
    else:
        import msvcrt
        with (directory / ".vertice.lock").open("a+b") as handle:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def edit(path, delta, rev=None):
    path = Path(path)
    if not isinstance(delta, dict):
        raise Issue("patch", "envie um objeto JSON")
    with locked(path.parent):
        raw = read(path) if path.exists() else {}
        current = digest(raw) if path.exists() else "new"
        if rev is not None and rev != current:
            raise Issue("conflict", "revisão desatualizada", rev=current)
        result = merge(raw, delta)
        _, summary = validate(result)
        changed = current != summary["rev"]
        if changed:
            # Save compact nested values so that the file fits the same input limit.
            text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                new = Path(tmp) / "scene.json"
                new.write_text(text, encoding="utf8")
                os.replace(new, path)
    return {"ok": True, "changed": changed, **summary}


def check(raw, formats=("stats",), quality="draft", frame=1, budget=DEFAULT_BUDGET, target=None):
    scene, summary = validate(raw)
    estimate = plan(scene, formats, quality, frame, budget, target)
    return {"ok": True, **summary, "plan": estimate}


def runtime():
    """Blender binary, or a Python interpreter that can import the bpy module.

    Order: BLENDER (binary), VERTICE_PYTHON (Python with bpy), blender on PATH,
    then the current interpreter when bpy is importable."""
    explicit = os.environ.get("BLENDER")
    if explicit:
        binary = shutil.which(explicit)
        if not binary:
            raise Issue("blender", f"BLENDER não encontrado: {explicit}")
        return "blender", Path(binary).resolve()
    python = os.environ.get("VERTICE_PYTHON")
    if python:
        found = shutil.which(python)
        if not found:
            raise Issue("blender", f"VERTICE_PYTHON não encontrado: {python}")
        return "bpy", Path(found)
    binary = shutil.which("blender")
    if binary:
        return "blender", Path(binary).resolve()
    import importlib.util
    if importlib.util.find_spec("bpy"):
        return "bpy", Path(sys.executable)
    raise Issue("blender", "instale o Blender 4.3, defina BLENDER=/caminho/blender "
                "ou use um Python com o módulo bpy (pip install bpy==4.3.0, VERTICE_PYTHON=...)")


def engine_id():
    mode, binary = runtime()
    stat = binary.stat()
    code = hashlib.sha256()
    for script in ("engine.py", "studio.py", "geometry.py", "api.py", "viewer.py", "armature.py"):
        code.update((HERE / script).read_bytes())
    return (mode, str(binary)), [mode, str(binary), stat.st_size, stat.st_mtime_ns, code.hexdigest()]


def worker(binary, folder, job, timeout):
    mode, binary = binary
    path = folder / "job.json"
    # Keep the topological ordering of objects. Sorted JSON is only for fingerprints.
    path.write_text(json.dumps(job, allow_nan=False), encoding="utf8")
    if mode == "bpy":
        args = [binary, str(HERE / "engine.py"), "--", str(path)]
    else:
        args = [binary, "--background", "--factory-startup", "--disable-autoexec",
                "--python-exit-code", "1", "--python", str(HERE / "engine.py"), "--", str(path)]
    env = dict(os.environ, BLENDER_USER_CONFIG=str(folder / "config"),
               BLENDER_USER_EXTENSIONS=str(folder / "extensions"))
    log = folder / "blender.log"
    try:
        with log.open("wb") as out:
            run = subprocess.run(args, stdout=out, stderr=subprocess.STDOUT, cwd=folder,
                                 env=env, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as err:
        raise Issue("timeout", f"Blender excedeu {timeout} s") from err
    if run.returncode or not (folder / "result.json").exists():
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 4096))
            lines = stream.read().decode(errors="replace").splitlines()
        errors = [line for line in lines if "Error:" in line or "Exception:" in line]
        message = errors[-1] if errors else " ".join(lines[-5:])
        raise Issue("engine", message[-600:] or f"Blender saiu com código {run.returncode}")
    return read(folder / "result.json")


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def filenames(fmt):
    if fmt == "stats":
        return []
    if fmt == "obj":
        return ["scene.obj", "scene.mtl"]
    if fmt == "preview":
        return ["preview.png"]
    return ["scene." + fmt]


def cached(folder, fmt):
    try:
        record = read(folder / "meta.json")
        for name in filenames(fmt):
            path = folder / name
            if path.is_symlink() or checksum(path) != record["hashes"][name]:
                return None
        return record["result"]
    except (OSError, KeyError, TypeError, Issue):
        return None


def publish(tmp, folder, fmt, result):
    with tempfile.TemporaryDirectory(dir=folder.parent) as work:
        stage = Path(work)
        hashes = {}
        for name in filenames(fmt):
            path = tmp / name
            if not path.exists() or path.stat().st_size == 0:
                raise Issue("engine", f"arquivo não produzido: {name}")
            hashes[name] = checksum(path)
            os.replace(path, stage / name)
        record = {"result": result, "hashes": hashes}
        (stage / "meta.json").write_text(json.dumps(record), encoding="utf8")
        if folder.exists():
            # Never follow or recursively delete an existing user directory.
            if folder.is_symlink() or not folder.is_dir():
                raise Issue("cache", "destino de cache inválido")
            for name in [*hashes, "meta.json"]:
                os.replace(stage / name, folder / name)
        else:
            os.replace(stage, folder)


def build(raw, out="out", formats=("stats",), quality="draft", frame=1, budget=DEFAULT_BUDGET,
          target=None, timeout=600):
    scene, summary = validate(raw)
    formats = list(dict.fromkeys(formats))
    estimate = plan(scene, formats, quality, frame, budget, target)
    if timeout <= 0:
        raise Issue("timeout", "timeout deve ser positivo")
    binary, engine = engine_id()
    root = Path(out).resolve()
    scene_id = digest([engine, scene])

    def destination(fmt):
        key = [scene_id, fmt]
        if fmt not in ("glb", "mp4", "html"):
            key.append(frame)
        if fmt in ("png", "mp4", "blend", "preview"):
            key += [estimate["size"], estimate["samples"]]
        if fmt == "stats":
            key.append(target)
        return root / digest(key)

    with locked(root):
        locations = {fmt: destination(fmt) for fmt in formats}
        hits = {}
        for fmt, folder in locations.items():
            if folder.is_symlink():
                raise Issue("cache", "link simbólico não permitido no cache")
            value = cached(folder, fmt)
            if value is not None:
                hits[fmt] = value
        missing = [fmt for fmt in formats if fmt not in hits]
        cost = 0
        if missing:
            work = plan(scene, missing, estimate["profile"], frame, budget, target if "stats" in missing else None)
            cost = work["mp_samples"]
            if not work["within_budget"]:
                raise Issue("budget", "reduza a qualidade, dimensões ou duração",
                            needed=cost, budget=budget, unit="MP-samples")
            job = {"scene": scene, "formats": missing, "plan": work, "frame": frame,
                   "target": target if "stats" in missing else None, "max_tris": MAX_TRIS,
                   "preview": list(PREVIEW)}
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                result = worker(binary, Path(tmp), job, timeout)
                for fmt in missing:
                    publish(Path(tmp), locations[fmt], fmt, result)
                if "stats" not in formats:
                    publish(Path(tmp), destination("stats"), "stats", result)
        else:
            result = next(iter(hits.values()))
        reply = {"ok": True, "rev": summary["rev"], "cached": list(hits),
                 "mp_samples": cost, "blender": result["blender"]}
        if "stats" in formats:
            reply["stats"] = hits.get("stats", result)["stats"]
        files = {fmt: str(folder / filenames(fmt)[0]) for fmt, folder in locations.items() if fmt != "stats"}
        if files:
            reply["files"] = files
        if {"png", "mp4", "blend", "preview"}.intersection(formats):
            reply.update(profile=estimate["profile"], size=estimate["size"], samples=estimate["samples"], denoise=result["denoise"])
        return reply
