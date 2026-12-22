"""Exact Addressables addresses of the installed game, read from its own catalog.

The game ships the list of everything `Addressables.LoadAssetAsync` accepts (`StreamingAssets/aa/catalog.json`) and
the English display names (`StreamingAssets/Language/en`). An address written from memory fails only at runtime, so
`forge assets` answers "what is it called" and `forge audit` checks the addresses a mod already uses. Read-only.
"""
from __future__ import annotations

import base64
from functools import lru_cache
import json
from pathlib import Path
import re
import struct

STREAMING = "Risk of Rain 2_Data/StreamingAssets"
_GUID = re.compile(r"[0-9a-f]{32}\Z")
# A whole string literal that is an address: a RoR2/ path with an extension and no interpolation holes.
_LITERAL = re.compile(r'"(RoR2/[^"{}\r\n]+\.[A-Za-z0-9]+)"')
_NAME_TOKEN = re.compile(r'"(?:(ITEM|EQUIPMENT|ARTIFACT|ELITE|MAP)_)?([A-Z0-9_]+?)(?:_BODY)?_(?:NAME|TITLE)"\s*:\s*'
                         r'"((?:[^"\\]|\\.)*)"')


def _key(data: bytes, offset: int) -> str | None:
    kind = data[offset]
    if kind not in (0, 1):          # numeric label keys carry no address
        return None
    size = struct.unpack_from("<i", data, offset + 1)[0]
    return data[offset + 5:offset + 5 + size].decode("ascii" if kind == 0 else "utf-16-le")


def parse_catalog(catalog: dict) -> dict[str, dict]:
    """address -> {"types": [class names], "guid": str | None} from Unity's Addressables 1.x catalog format."""
    keys, buckets, entries = (base64.b64decode(catalog[name]) for name in
                              ("m_KeyDataString", "m_BucketDataString", "m_EntryDataString"))
    classes = [row["m_ClassName"] for row in catalog["m_resourceTypes"]]
    # An entry is seven int32: internal id, provider, dependency key, dependency hash, data, primary key, type.
    kinds = [classes[struct.unpack_from("<i", entries, 4 + 28 * index + 24)[0]]
             for index in range(struct.unpack_from("<i", entries)[0])]
    found, guids, position = {}, {}, 4
    for _ in range(struct.unpack_from("<i", buckets)[0]):
        offset, count = struct.unpack_from("<2i", buckets, position)
        members = struct.unpack_from(f"<{count}i", buckets, position + 8)
        position += 8 + 4 * count
        key = _key(keys, offset)
        if key is None or not members:
            continue
        if _GUID.match(key):
            guids[members] = key
        elif "/" in key and not key.endswith(".bundle"):
            found[key] = members
    return {address: {"types": list(dict.fromkeys(kinds[index] for index in members)), "guid": guids.get(members)}
            for address, members in found.items()}


@lru_cache(maxsize=2)
def _load(path: str, stamp: int) -> dict[str, dict]:
    try:
        return parse_catalog(json.loads(Path(path).read_text(encoding="utf-8")))
    except (KeyError, ValueError, IndexError, TypeError, struct.error) as error:
        raise ValueError(f"The game's asset catalog has a format this version cannot read ({type(error).__name__}: "
                         f"{error}); a game update may have moved to another Addressables version.") from error


def _streaming() -> Path | None:
    from .core import discover
    game = discover().get("game_dir")
    folder = Path(game) / STREAMING if game else None
    return folder if folder and (folder / "aa/catalog.json").is_file() else None


def installed(folder: Path | None = None) -> dict[str, dict] | None:
    """The installed game's addresses, or None when there is no game to read."""
    folder = folder or _streaming()
    if folder is None:
        return None
    path = folder / "aa/catalog.json"
    return _load(str(path), path.stat().st_mtime_ns)


def display_names(folder: Path, query: str) -> list[dict]:
    """English display names equal to or containing the query, with the internal name their token carries."""
    wanted, rows = query.casefold(), {}
    for path in sorted((folder / "Language/en").glob("*.json")):
        for kind, internal, text in _NAME_TOKEN.findall(path.read_text(encoding="utf-8-sig", errors="replace")):
            shown = text.replace('\\"', '"')
            if wanted in shown.casefold() and not internal.startswith("ACHIEVEMENT_"):
                rows.setdefault((shown.casefold() != wanted, len(shown), internal),
                                {"name": shown, "internal": internal} | ({"kind": kind.lower()} if kind else {}))
    return [rows[key] for key in sorted(rows)]


def search(query: str, kind: str | None = None, limit: int = 20) -> dict:
    if not query.strip() or len(query) > 256:
        raise ValueError("Supply a search of 1-256 characters: part of an address, or an in-game English name.")
    if not 1 <= limit <= 500:
        raise ValueError("Return 1-500 addresses.")
    folder = _streaming()
    if folder is None:
        raise ValueError("No installed game with StreamingAssets/aa/catalog.json was found; run `forge doctor`, or set "
                         "ROR2_GAME_DIR.")
    catalog = installed(folder)
    names = display_names(folder, query.strip())[:6]
    # "Mithrix" is Brother and "MUL-T" is Toolbot in every address: an exact in-game name is searched by its internal
    # name first, then the query as written, then the names that only contain it.
    exact = [name for name in names if name["name"].casefold() == query.strip().casefold()]
    searches = [[word for word in name["internal"].casefold().split("_") if word] for name in exact]
    searches.append(query.casefold().split())
    searches += [[word for word in name["internal"].casefold().split("_") if word] for name in names if name not in exact]
    short = kind.casefold().rsplit(".", 1)[-1] if kind else None
    ranked, of_type = [], {}
    for address, row in catalog.items():
        lowered = address.casefold()
        rank = next((index for index, words in enumerate(searches) if all(word in lowered for word in words)), None)
        if rank is None:
            continue
        shorts = [name.rsplit(".", 1)[-1] for name in row["types"]]
        for name in shorts:
            of_type[name] = of_type.get(name, 0) + 1
        if short and short not in (name.casefold() for name in shorts):
            continue
        stem = lowered.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        word = searches[rank][-1]
        closeness = 0 if stem in (word, word + "body") else 1 if stem.startswith(word) else 2
        ranked.append((lowered != query.casefold(), rank, closeness, len(stem), address, row))
    ranked.sort(key=lambda item: item[:5])
    return {"query": query, "names": names, "total": len(ranked), "truncated": len(ranked) > limit,
            "types": dict(sorted(of_type.items(), key=lambda item: (-item[1], item[0]))[:12]),
            "assets": [{"address": item[4], "types": item[5]["types"], "guid": item[5]["guid"]} for item in ranked[:limit]],
            "load": 'Addressables.LoadAssetAsync<TYPE>("ADDRESS").WaitForCompletion(), or new AssetReferenceT<TYPE>("GUID") '
                    "where a game field wants a reference; TYPE is one of the listed types"}


def check_literals(source: str) -> dict:
    """Every literal RoR2/ address in C# source that the installed game's catalog does not contain."""
    used = sorted(set(_LITERAL.findall(source)))
    if not used:
        return {"status": "none", "checked": 0, "missing": []}
    try:
        catalog = installed()
    except ValueError as error:
        return {"status": "unchecked", "reason": str(error), "checked": 0, "missing": []}
    if catalog is None:
        return {"status": "unchecked", "reason": "no installed game to read the catalog from", "checked": 0, "missing": []}
    by_file: dict[str, list[str]] = {}
    for address in catalog:
        by_file.setdefault(address.rsplit("/", 1)[-1].casefold(), []).append(address)
    missing = [{"address": address, "same_file": sorted(by_file.get(address.rsplit("/", 1)[-1].casefold(), []))[:3]}
               for address in used if address not in catalog]
    return {"status": "checked", "checked": len(used), "missing": missing}
