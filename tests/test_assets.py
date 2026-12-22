"""The asset catalog reader, its search, and the audit check built on it, on a catalog encoded the way Unity writes it."""
import base64
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

from ror2forge import assets, core

BODY, ICON, SKIN = ("RoR2/Base/Brother/BrotherBody.prefab", "RoR2/Base/Brother/texBrotherIcon.png",
                    "RoR2/Base/Commando/skinCommandoAlt.asset")
GUIDS = {BODY: "a" * 32, ICON: "b" * 32, SKIN: "c" * 32}


def encode() -> dict:
    """Three assets. The icon has two entries (texture and sprite); a bundle and a numeric label key must be ignored."""
    classes = ["UnityEngine.GameObject", "UnityEngine.Texture2D", "UnityEngine.Sprite", "RoR2.SkinDef", "Bundle"]
    entry_types, owners = [0, 1, 2, 3, 4], {BODY: (0,), ICON: (1, 2), SKIN: (3,), "x_assets/all.bundle": (4,)}
    keys, buckets = bytearray(struct.pack("<i", 8)), bytearray()
    rows = [(name, members) for name, members in owners.items()]
    rows += [(GUIDS[name], owners[name]) for name in GUIDS] + [(1234, (0, 1))]
    buckets += struct.pack("<i", len(rows))
    for key, members in rows:
        offset = len(keys)
        keys += b"\4" + struct.pack("<i", key) if isinstance(key, int) else b"\0" + struct.pack("<i", len(key)) + key.encode()
        buckets += struct.pack("<2i", offset, len(members)) + struct.pack(f"<{len(members)}i", *members)
    entries = struct.pack("<i", len(entry_types)) + b"".join(struct.pack("<7i", i, 0, -1, 0, -1, 0, kind)
                                                             for i, kind in enumerate(entry_types))
    return {"m_KeyDataString": base64.b64encode(bytes(keys)).decode(), "m_BucketDataString": base64.b64encode(bytes(buckets)).decode(),
            "m_EntryDataString": base64.b64encode(entries).decode(), "m_resourceTypes": [{"m_ClassName": name} for name in classes]}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name)
        folder = self.game / assets.STREAMING
        (folder / "aa").mkdir(parents=True)
        (folder / "Language/en").mkdir(parents=True)
        (folder / "aa/catalog.json").write_text(json.dumps(encode()), encoding="utf-8")
        (folder / "Language/en/Bodies.json").write_text(
            '{"strings": {"BROTHER_BODY_NAME": "Mithrix", "ACHIEVEMENT_BROTHER_NAME": "Mithrix: Won"}}', encoding="utf-8")
        found = mock.patch.object(core, "discover", return_value={"game_dir": str(self.game), "profiles": []})
        found.start()
        self.addCleanup(found.stop)

    def test_addresses_types_and_guids_come_out_of_the_catalog(self):
        catalog = assets.installed()
        self.assertEqual(set(catalog), {BODY, ICON, SKIN})
        self.assertEqual(catalog[ICON], {"types": ["UnityEngine.Texture2D", "UnityEngine.Sprite"], "guid": "b" * 32})

    def test_an_in_game_name_finds_the_internal_one(self):
        result = assets.search("mithrix")
        self.assertEqual(result["names"], [{"name": "Mithrix", "internal": "BROTHER"}])
        self.assertEqual([row["address"] for row in result["assets"]], [BODY, ICON])
        self.assertEqual([row["address"] for row in assets.search("mithrix", "Sprite")["assets"]], [ICON])
        self.assertEqual(assets.search("skin commando", "RoR2.SkinDef")["total"], 1)

    def test_a_catalog_from_another_addressables_version_is_a_named_error(self):
        (self.game / assets.STREAMING / "aa/catalog.json").write_text('{"m_KeyDataString": ""}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "catalog has a format"):
            assets.search("brother")

    def audit(self, body: str) -> dict:
        mod = self.game / "Mod"
        (mod / "src").mkdir(parents=True, exist_ok=True)
        (mod / "manifest.json").write_text(json.dumps({"name": "Mod", "version_number": "1.0.0", "website_url": "",
                                                       "description": "d", "dependencies": []}), encoding="utf-8")
        (mod / "src/P.cs").write_text("class P { void A() { %s } }" % body, encoding="utf-8")
        return core.audit_project(mod)

    def test_audit_names_an_address_the_game_does_not_have(self):
        result = self.audit(f'Load("{BODY}"); Load("RoR2/Base/BrotherBody.prefab"); /* "RoR2/Old/Gone.prefab" */ '
                            'Load($"RoR2/Base/{name}.prefab");')
        self.assertEqual(result["addresses"]["checked"], 2)
        self.assertEqual(len(result["warnings"]), 1, result["warnings"])
        self.assertIn(BODY, result["warnings"][0])

    def test_without_a_game_the_audit_says_unchecked(self):
        with mock.patch.object(core, "discover", return_value={"game_dir": None, "profiles": []}):
            result = self.audit('Load("RoR2/Base/Nope.prefab");')
        self.assertEqual((result["addresses"]["status"], result["warnings"]), ("unchecked", []))


SOURCE = """using System;

namespace RoR2;

public class Body : Base
{
	public struct Args
	{
		public int inner;
	}

	[SerializeField]
	private float _speed = 1f;

	public float speed => _speed;

	[Obsolete("Use Give2 instead", false)]
	public void Give(int count = 1)
	{
		if (count > 0)
		{
			Give2(count);
		}
	}

	public void Give2(int count = 1, string note = "a = b")
	{
	}

	public void Give2(float count)
	{
	}
}
"""


class OutlineTests(unittest.TestCase):
    def setUp(self):
        for name, value in (("_declaring_assembly", Path("RoR2.dll")), ("sha256", "0"),
                            ("run_process", mock.Mock(stdout=SOURCE))):
            patch = mock.patch.object(core, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_outline_lists_signatures_without_bodies(self):
        result = core.outline("RoR2.Body")
        self.assertEqual(result["members"], ["public struct Args", "public float speed",
                                             'public void Give(int count = 1)  // [Obsolete("Use Give2 instead", false)]',
                                             'public void Give2(int count = 1, string note = "a = b")', "public void Give2(float count)"])
        self.assertEqual(core.outline("RoR2.Body", find="_SPEED")["members"], ["private float _speed"])

    def test_a_plain_member_name_returns_every_overload_and_a_typo_names_the_close_one(self):
        source = core.inspect("RoR2.Body", member="Give2")["source"]
        self.assertEqual(source.count("public void Give2("), 2)
        self.assertNotIn("public void Give(", source)
        self.assertIn("Give2(count);", core.inspect("RoR2.Body", member="Give")["source"])
        with self.assertRaisesRegex(ValueError, "close: Give, Give2"):
            core.inspect("RoR2.Body", member="Give3")


if __name__ == "__main__":
    unittest.main()
