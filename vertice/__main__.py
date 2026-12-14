"""One JSON response on stdout, or a persistent MCP session over stdio."""

import argparse
import math
import sys

from . import api
from .contract import DEFAULT_BUDGET, MAX_BYTES, Issue, decode, encode
from .guide import guide
from .model import Scene
from .rigs import PRESETS
from .templates import template


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Issue("arguments", message)


def parser():
    p = Parser(prog="vertice")
    sub = p.add_subparsers(dest="op", required=True)
    sub.add_parser("guide").add_argument("topic", nargs="?", default="start")
    sub.add_parser("schema")
    sub.add_parser("template").add_argument("preset", choices=PRESETS)
    get = sub.add_parser("get")
    get.add_argument("scene")
    get.add_argument("pointer", nargs="?")
    edit = sub.add_parser("edit")
    edit.add_argument("scene")
    edit.add_argument("patch", help="JSON, @arquivo ou - para stdin")
    edit.add_argument("--rev")
    for name in ("check", "build"):
        task = sub.add_parser(name)
        task.add_argument("scene")
        task.add_argument("--to", default="stats")
        task.add_argument("--quality", default="draft")
        task.add_argument("--budget", type=float, default=DEFAULT_BUDGET)
        task.add_argument("--frame", type=int, default=1)
        task.add_argument("--target")
        if name == "build":
            task.add_argument("--out", default="out")
            task.add_argument("--timeout", type=int, default=600)
    mcp = sub.add_parser("mcp")
    mcp.add_argument("--root", required=True)
    mcp.add_argument("--budget", type=float, default=DEFAULT_BUDGET)
    return p


def stdin():
    return decode(sys.stdin.buffer.read(MAX_BYTES + 1))


def dispatch(args):
    if args.op == "guide":
        return guide(args.topic)
    if args.op == "template":
        return template(args.preset)
    if args.op == "schema":
        return Scene.model_json_schema()
    if args.op == "mcp":
        from .server import create_server
        if not math.isfinite(args.budget) or args.budget < 0:
            raise Issue("budget", "orçamento inválido")
        create_server(args.root, args.budget).run(transport="stdio")
        return None
    if args.op == "edit":
        if args.patch.startswith("@"):
            patch = api.read(args.patch[1:])
        else:
            patch = stdin() if args.patch == "-" else decode(args.patch)
        return api.edit(args.scene, patch, args.rev)
    raw = stdin() if args.scene == "-" else api.read(args.scene)
    if args.op == "get":
        return api.inspect_scene(raw, args.pointer)
    opts = dict(formats=args.to.split(","), quality=args.quality, frame=args.frame,
                budget=args.budget, target=args.target)
    if args.op == "check":
        return api.check(raw, **opts)
    return api.build(raw, args.out, timeout=args.timeout, **opts)


def main():
    try:
        result = dispatch(parser().parse_args())
        if result is not None:
            print(encode(result))
        return 0
    except Issue as err:
        print(encode(err.payload))
    except (OSError, ValueError, RecursionError) as err:
        print(encode({"ok": False, "error": "input", "message": str(err)[:250]}))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
