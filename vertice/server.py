"""Local stdio MCP adapter. Only named JSON scenes in the specified workspace."""

import re
from pathlib import Path

from . import api
from .contract import DEFAULT_BUDGET, Issue, encode
from .guide import guide


def create_server(root, max_budget=DEFAULT_BUDGET):
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as err:
        raise Issue("mcp", "instale com python -m pip install '.[mcp]'") from err

    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    app = FastMCP("vertice3d", instructions="Local Blender. Start with guide. Use compact patches and stats.")

    def path(name):
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,47}", name):
            raise Issue("name", "nome de cena inválido")
        file = root / (name + ".json")
        if file.is_symlink() or (root / ".vertice").is_symlink():
            raise Issue("name", "links simbólicos não são permitidos")
        return file

    def call(fn):
        try:
            return encode(fn())
        except Issue as err:
            return encode(err.payload)
        except (OSError, ValueError, RecursionError) as err:
            return encode({"ok": False, "error": "input", "message": str(err)[:250]})

    @app.tool(name="guide", structured_output=False)
    def reference(topic: str = "start") -> str:
        """Get compact scene syntax by topic. Start lists topics."""
        return call(lambda: guide(topic))

    @app.tool(name="get", structured_output=False)
    def get(name: str, pointer: str | None = None) -> str:
        """Scene IDs and revision, or JSON Pointer e.g. /objects/wheel."""
        return call(lambda: api.inspect_scene(api.read(path(name)), pointer))

    @app.tool(name="edit", structured_output=False)
    def edit(name: str, patch: dict, rev: str | None = None) -> str:
        """Create or edit via JSON Merge Patch. Optional rev checks conflicts, new requires absence."""
        return call(lambda: api.edit(path(name), patch, rev))

    @app.tool(name="build", structured_output=False)
    def build(name: str, formats: str = "stats", quality: str = "draft", frame: int = 1,
              target: str | None = None, check: bool = False, budget: float | None = None) -> str:
        """Comma-separated stats,glb,blend,obj,stl,png,mp4,preview,html. check=true estimates only. Budget in MP-samples."""
        def execute():
            raw = api.read(path(name))
            opts = dict(formats=formats.split(","), quality=quality, frame=frame, target=target,
                        budget=max_budget if budget is None else min(budget, max_budget))
            if check:
                return api.check(raw, **opts)
            return api.build(raw, root / ".vertice", **opts)
        return call(execute)

    return app
