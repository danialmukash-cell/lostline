"""The files that put the server online. The image itself is built and started by GitHub Actions."""

import re
import tomllib
import unittest
from pathlib import Path

import serve

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class Start(unittest.TestCase):
    def test_the_public_address_comes_from_the_host(self):
        for env, address in [
            ({}, ""),
            ({"FLY_APP_NAME": "my-desk"}, "https://my-desk.fly.dev"),
            (
                {"RENDER_EXTERNAL_URL": "https://my-desk.onrender.com"},
                "https://my-desk.onrender.com",
            ),
            # A domain of one's own wins.
            (
                {"PUBLIC_BASE_URL": "https://desk.example.org", "FLY_APP_NAME": "my-desk"},
                "https://desk.example.org",
            ),
            ({"PUBLIC_BASE_URL": "", "FLY_APP_NAME": "my-desk"}, "https://my-desk.fly.dev"),
        ]:
            with self.subTest(env):
                self.assertEqual(serve.public_address(env), address)

    def test_the_port_comes_from_the_host(self):
        for env, port in [({}, "8000"), ({"PORT": "10000"}, "10000"), ({"PORT": ""}, "8000")]:
            with self.subTest(env):
                command = serve.command(env)
                self.assertEqual(command[command.index("--port") + 1], port)


class Files(unittest.TestCase):
    def test_every_copied_file_reaches_the_builder(self):
        allowed = {
            line[1:].rstrip("/*") for line in read(".dockerignore").split() if line.startswith("!")
        }
        copied = [
            name.rstrip("/")
            for line in re.findall(r"^COPY (.+)$", read("Dockerfile"), re.M)
            for name in line.split()[:-1]
        ]
        self.assertIn("serve.py", copied)
        for name in copied:
            with self.subTest(name):
                self.assertIn(name, allowed)
                self.assertTrue((ROOT / name).exists())

    def test_the_reports_are_kept_on_the_disk(self):
        folder = re.search(r"LOSTLINE_DB=(\S+)/[\w.]+", read("Dockerfile"))[1]
        fly = tomllib.loads(read("fly.toml"))
        self.assertEqual(fly["mounts"]["destination"], folder)
        self.assertIn(f"mountPath: {folder}\n", read("render.yaml"))

    def test_the_server_never_sleeps_and_stays_in_the_free_size(self):
        fly = tomllib.loads(read("fly.toml"))
        web = fly["http_service"]
        self.assertEqual(web["auto_stop_machines"], "off")
        self.assertEqual(str(web["internal_port"]), serve.PORT)
        self.assertEqual([check["path"] for check in web["checks"]], ["/health"])
        self.assertEqual(
            [(vm["size"], vm["memory"]) for vm in fly["vm"]], [("shared-cpu-1x", "512mb")]
        )


if __name__ == "__main__":
    unittest.main()
