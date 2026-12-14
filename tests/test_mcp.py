import importlib.util
import json
import socket
import sys
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional mcp package unavailable")
class MCPTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # asyncio uses a socket pair to wake the stdio worker thread.
        try:
            left, right = socket.socketpair()
            with left, right:
                left.send(b"x")
        except PermissionError:
            self.skipTest("sandbox blocks asyncio socketpair")

    async def test_stdio_round_trip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as root:
            config = StdioServerParameters(command=sys.executable,
                args=["-m", "vertice", "mcp", "--root", root, "--budget", "0"])
            async with stdio_client(config) as channels, ClientSession(*channels) as client:
                await client.initialize()
                self.assertEqual({t.name for t in (await client.list_tools()).tools},
                                 {"get", "edit", "build", "guide"})

                async def call(tool, **args):
                    result = await client.call_tool(tool, args)
                    self.assertFalse(result.isError, result.content)
                    return json.loads(result.content[0].text)

                patch = (await call("guide"))["minimal"]
                self.assertTrue((await call("edit", name="case", patch=patch, rev="new"))["ok"])
                self.assertEqual((await call("get", name="case"))["ids"], ["ball"])
                denied = await call("build", name="case", formats="png", check=True, budget=50)
                self.assertFalse(denied["plan"]["within_budget"])
                self.assertEqual((await call("edit", name="../bad", patch=patch))["error"], "name")
                face = await call("guide", topic="template-face")
                saved = await call("edit", name="portrait", patch=face, rev="new")
                self.assertEqual(saved["bones"], len(await call("guide", topic="bones-face")))
                check = await call("build", name="portrait", formats="glb", check=True)
                self.assertTrue(check["plan"]["within_budget"])
