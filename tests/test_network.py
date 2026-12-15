"""Read actual registry data only on opt-in. Do not pin today's release count or tags."""

import json
import os
import urllib.request

import pytest

from node.index import releases
from node.platforms import DEFAULT_MIRROR, Target
from node.release import archive, shasums_url, with_digest
from node.selector import resolve
from npm.registry import DEFAULT_REGISTRY, decode
from npm.releases import Catalog, SelectionError
from npm.semver import satisfies

pytestmark = pytest.mark.skipif(os.environ.get("HFX_NETWORK_TESTS") != "1", reason="set HFX_NETWORK_TESTS=1")


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=35) as response:
        return response.read()


def test_node_platform_archives_match_public_checksums():
    data = json.loads(fetch(f"{DEFAULT_MIRROR}/index.json"))
    rows = releases(data)
    assert len(rows) == len({r["version"] for r in data})
    sums = {}
    for platform, arch in (("linux", "x64"), ("macos", "arm64"), ("windows", "x64")):
        target = Target.for_platform(platform, arch)
        row = resolve(rows, "", target, "^24.22.3 || >=26.13.1", DEFAULT_MIRROR)
        assert row.lts and row.npm
        assert satisfies(row.version, "^24.22.3 || >=26.13.1")
        spec = archive(row, target)
        url = shasums_url(spec)
        if url not in sums:
            sums[url] = fetch(url).decode()
        assert len(with_digest(spec, sums[url]).sha256) == 64


def test_dsh_releases_are_independent_of_tags():
    document = json.loads(fetch(f"{DEFAULT_REGISTRY}/@deepseek-ai%2Fdsh"))
    catalog = Catalog(decode(document))
    assert catalog.releases
    assert all(row.usable for row in catalog.releases)
    assert len(catalog.releases) == len(document["versions"])
    preview = next(row for row in catalog.releases if row.version.preview)
    assert catalog.resolve(preview.version.text) == preview
    if catalog.stable:
        assert not catalog.resolve("").version.preview
    else:
        with pytest.raises(SelectionError, match="noStable"):
            catalog.resolve("")
