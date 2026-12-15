import json
import unittest

from node import release as node_release
from node.index import releases
from node.platforms import DEFAULT_MIRROR, MUSL_MIRROR, ReleaseError, Target, machine_arch
from node.selector import resolve, unavailable
from tests.support import FIXTURES

INDEX = json.loads((FIXTURES / "node-index.json").read_text())
SHASUMS = (FIXTURES / "node-v24.11.0-SHASUMS256.txt").read_text()


def select(index, request, platform, arch, mirror=DEFAULT_MIRROR, libc="glibc", engine=None):
    target = Target.for_platform(platform, arch, libc)
    row = resolve(releases(index), request, target, engine, mirror)
    return node_release.archive(row, target, mirror)


def test_index_keeps_every_version_and_sorts_semantically():
    data = [
        *reversed(INDEX),
        None,
        {},
        {"version": "v1.1.1", "files": ["linux-x64"]},
        {"version": "v1.2.0", "files": ["win-x64-zip"], "npm": "2"},
    ]
    rows = releases(data)
    assert len(rows) == len(INDEX) + 2
    assert [row.version.text for row in rows[:2]] == ["27.0.0-alpha.0.0.0", "26.13.1"]
    platform = Target.for_platform("linux", "x64")
    assert unavailable(rows[-1], platform, None) == "npm"
    assert unavailable(rows[-2], platform, None) == "platform"
    assert unavailable(rows[0], platform, ">=24") == "engine"
    assert select(data, "", "linux", "x64", engine="^24.22.3 || >=26.13.1").version == "26.13.1"
    assert select(data, "latest", "linux", "x64", engine="^24").version == "24.22.3"
    assert select(data, "v27.0.0-alpha.0.0.0", "linux", "x64").version == "27.0.0-alpha.0.0.0"


class NodeReleaseTest(unittest.TestCase):
    def test_archive_per_platform_and_arch(self) -> None:
        expected = {
            ("linux", "x64"): "node-v24.22.3-linux-x64.tar.xz",
            ("linux", "arm64"): "node-v24.22.3-linux-arm64.tar.xz",
            ("macos", "arm64"): "node-v24.22.3-darwin-arm64.tar.xz",
            ("macos", "x64"): "node-v24.22.3-darwin-x64.tar.xz",
            ("windows", "x64"): "node-v24.22.3-win-x64.zip",
            ("windows", "arm64"): "node-v24.22.3-win-arm64.zip",
        }
        for (platform, arch), filename in expected.items():
            with self.subTest(platform=platform, arch=arch):
                release = select(INDEX, "24", platform, arch)
                self.assertEqual(release.filename, filename)
                self.assertEqual(release.url, f"https://nodejs.org/dist/v24.22.3/{filename}")

    def test_spec_kinds(self) -> None:
        self.assertEqual(select(INDEX, "lts", "linux", "x64").version, "26.13.1")
        # Without an engine range, latest includes published prereleases.
        self.assertEqual(select(INDEX, "latest", "linux", "x64").version, "27.0.0-alpha.0.0.0")
        # A major names its newest release, so it moves on as the index does.
        self.assertEqual(select(INDEX, "24", "linux", "x64").version, "24.22.3")
        older = [entry for entry in INDEX if entry["version"] != "v24.22.3"]
        self.assertEqual(select(older, "24", "linux", "x64").version, "24.11.0")
        self.assertEqual(select(INDEX, "24.11.0", "linux", "x64").version, "24.11.0")
        self.assertEqual(select(INDEX, "26", "linux", "x64").version, "26.13.1")
        # A pre-release major is never chosen.
        with self.assertRaises(ReleaseError):
            select(INDEX, "27", "linux", "x64")
        with self.assertRaises(ReleaseError):
            select(INDEX, "24.8.0", "linux", "x64", engine=">=24.9.0")
        with self.assertRaises(ReleaseError):
            select(INDEX, "24", "freebsd", "x64")

    def test_mirror(self) -> None:
        release = select(INDEX, "24.11.0", "windows", "x64", "https://cdn.npmmirror.com/binaries/node/")
        self.assertEqual(release.url, "https://cdn.npmmirror.com/binaries/node/v24.11.0/node-v24.11.0-win-x64.zip")
        self.assertEqual(
            node_release.shasums_url(release),
            "https://cdn.npmmirror.com/binaries/node/v24.11.0/SHASUMS256.txt",
        )

    def test_digest_from_shasums(self) -> None:
        expected = {
            "linux": "46da9a098973ab7ba4fca76945581ecb2eaf468de347173897044382f10e0a0a",
            "macos": "30bbe12b71f5b89ba44e15dc0cfaf3c733538d46ee375691534b7bbe622225cc",
            "windows": "1054540bce22b54ec7e50ebc078ec5d090700a77657607a58f6a64df21f49fdd",
        }
        for platform, digest in expected.items():
            arch = "arm64" if platform == "macos" else "x64"
            release = node_release.with_digest(select(INDEX, "24.11.0", platform, arch), SHASUMS)
            self.assertEqual(release.sha256, digest)
        with self.assertRaises(ReleaseError):
            node_release.with_digest(select(INDEX, "24.11.0", "linux", "x64"), "")

    def test_musl_takes_the_musl_build_or_says_where_one_is(self) -> None:
        release = select(INDEX, "24", "linux", "x64", libc="musl")
        self.assertEqual(release.filename, "node-v24.22.3-linux-x64-musl.tar.xz")
        self.assertEqual(release.url, "https://nodejs.org/dist/v24.22.3/node-v24.22.3-linux-x64-musl.tar.xz")
        # musl changes nothing elsewhere.
        self.assertEqual(select(INDEX, "24", "macos", "arm64", libc="musl").filename.count("musl"), 0)
        for node_spec, arch in (("24.11.0", "x64"), ("24", "arm64")):
            with self.subTest(spec=node_spec, arch=arch), self.assertRaises(ReleaseError) as refused:
                select(INDEX, node_spec, "linux", arch, "https://mirror.example/node", libc="musl")
            self.assertIn("musl", str(refused.exception))
            self.assertIn("https://mirror.example/node", str(refused.exception))
            self.assertIn(MUSL_MIRROR, str(refused.exception))

    def test_machine_names(self) -> None:
        self.assertEqual(machine_arch("x86_64"), "x64")
        self.assertEqual(machine_arch("AMD64"), "x64")
        self.assertEqual(machine_arch("aarch64"), "arm64")
        self.assertEqual(machine_arch("ARM64"), "arm64")
        with self.assertRaises(ReleaseError):
            machine_arch("riscv64")
