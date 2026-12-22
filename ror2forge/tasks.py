"""Task-aware guidance: decide what kind of mod is being built, then load only what it needs.

An agent asking "make Commando deal 10% more" should not be handed the survivor pipeline, the Unity editor route
and the Wwise audio path. This module maps a plain request to the categories it really names, with their documents,
frameworks and first types to inspect, and states what to avoid. It is data plus a scorer; it generates no C#.
"""
from __future__ import annotations

import re

# Each category lists the words that indicate it, the documents worth reading, the frameworks that matter, the types
# to `forge inspect` first (tests/test_live_game.py checks them against the installed game) and the checks to run before
# calling the work finished. `avoid` names the tempting wrong turn.
CATEGORIES: dict[str, dict] = {
    "stats": {
        "words": {"damage": 2, "stat": 2, "stats": 3, "buff multiplier": 2, "more health": 2, "speed": 1,
                  "attack speed": 2, "cooldown": 1, "recalculate": 3, "coefficient": 2, "balance": 1, "jump": 2,
                  "faster": 2, "slower": 2, "stronger": 2, "weaker": 2, "nerf": 3, "rebalance": 3, "health": 2,
                  "armor": 2, "regen": 2, "crit": 2, "movement": 2, "shield": 2, "bigger": 2, "smaller": 2,
                  "size": 1, "tankier": 2, "one shot": 1},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.RecalculateStats"],
        "optional": [],
        "inspect": ["RoR2.CharacterBody", "R2API.RecalculateStatsAPI"],
        "checks": ["stat changes applied through the stat-coefficient event, not per-frame field writes",
                   "one subscription, undone on destroy (scene changes must not stack handlers)"],
        "avoid": ["AssetBundles", "Unity editor", "content packs", "per-frame Update loops"],
        "template": "stats",
    },
    "config": {
        "words": {"config": 3, "settings": 2, "option": 2, "toggle": 2, "checkbox": 2, "slider": 1,
                  "risk of options": 3, "configurable": 3, "keybind": 3, "hotkey": 3},
        "docs": ["docs/RECIPES.md", "docs/THUNDERSTORE.md"],
        "required": [],
        "optional": ["RiskOfOptions"],
        "inspect": [],
        "checks": ["config entries bound once at Awake; no file I/O in hot paths"],
        "avoid": ["custom UI when the built-in config file is enough", "AssetBundles"],
        "template": "plugin",
    },
    "item": {
        "words": {"item": 3, "equipment": 3, "pickup": 2, "inventory": 2, "lunar": 2, "tier": 1, "drop": 1,
                  "on kill": 2, "proc": 2, "white": 1, "red": 1, "green": 1, "void item": 2, "scrap": 2},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.Items", "R2API.Language"],
        "optional": ["R2API.ContentManagement", "R2API.Prefab", "R2API.RecalculateStats"],
        "inspect": ["RoR2.ItemDef", "RoR2.EquipmentDef", "RoR2.Inventory", "RoR2.GlobalEventManager",
                    "R2API.CustomItem", "R2API.ItemAPI"],
        "checks": ["definition and pickup registered during the content-pack lifecycle",
                   "localization tokens exist for name/description/pickup", "item display rules set on models"],
        "avoid": ["adding to a frozen catalog at runtime", "guessing asset addresses: `forge assets` lists the real ones"],
        "template": "item",
    },
    "buff": {
        "words": {"buff": 3, "debuff": 3, "status effect": 3, "stack": 1, "bleed": 2, "burn": 2, "dot": 3,
                  "poison": 2, "stun": 2, "slow": 1, "freeze": 2},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.ContentManagement"],
        "optional": ["R2API.Dot", "R2API.RecalculateStats"],
        "inspect": ["RoR2.BuffDef", "RoR2.DotController", "RoR2.CharacterBody", "R2API.DotAPI"],
        "checks": ["buff def registered before catalogs finalize", "stacks cleared correctly on removal"],
        "avoid": ["per-frame buff ticking when the game already ticks stacks"],
        "template": "plugin",
    },
    "survivor": {
        "words": {"survivor": 4, "character": 3, "playable": 3, "hero": 2, "loadout": 2},
        "docs": ["docs/CHARACTER_PIPELINE.md", "docs/SURVIVOR_CHECKLIST.md", "docs/RUNTIME.md"],
        "required": ["R2API.ContentManagement", "R2API.Skins", "R2API.Prefab"],
        "optional": ["R2API.Skills", "R2API.Language", "R2API.Networking"],
        "inspect": ["RoR2.SurvivorDef", "RoR2.CharacterBody", "RoR2.SkillLocator", "RoR2.ModelLocator",
                    "R2API.ContentAddition"],
        "checks": ["body, hurtbox, camera, death state and item displays all set",
                   "skills registered with verified signatures", "every skin has a body/skin pair",
                   "texture memory measured, not assumed"],
        "avoid": ["shipping extracted game content as original work",
                  "URP/HDRP shaders in a built-in pipeline game"],
        "template": "plugin",
    },
    "skill": {
        "words": {"skill": 3, "ability": 3, "attack": 1, "cooldown": 2, "special": 1, "secondary": 2,
                  "primary": 2, "loadout": 2},
        "docs": ["docs/CHARACTER_PIPELINE.md", "docs/RUNTIME.md"],
        "required": ["R2API.ContentManagement"],
        "optional": ["R2API.Skills", "R2API.Networking", "R2API.Prefab"],
        "inspect": ["RoR2.Skills.SkillDef", "RoR2.Skills.SkillFamily", "RoR2.GenericSkill",
                    "EntityStates.BaseSkillState", "RoR2.BulletAttack", "RoR2.BlastAttack"],
        "checks": ["skill def fields verified against the assembly", "server authority for damage and spawns",
                   "cooldown/charges behave for host and client"],
        "avoid": ["inventing GenericSkill signatures", "client-side damage application"],
        "template": "plugin",
    },
    "enemy": {
        "words": {"enemy": 3, "monster": 3, "ai": 2, "director": 2, "spawn": 2, "boss": 2},
        "docs": ["docs/RUNTIME.md", "docs/RECIPES.md"],
        "required": ["R2API.ContentManagement", "R2API.Director"],
        "optional": ["R2API.Prefab", "R2API.Networking"],
        "inspect": ["RoR2.CharacterSpawnCard", "RoR2.DirectorCard", "RoR2.CharacterAI.BaseAI",
                    "RoR2.CharacterMaster", "R2API.DirectorAPI"],
        "checks": ["spawn cards registered with the director", "AI cost bounded; no per-frame global scans"],
        "avoid": ["FindObjectsOfType in AI update loops", "spawning networked objects without registration"],
        "template": "plugin",
    },
    "companion": {
        "words": {"companion": 3, "drone": 3, "minion": 3, "follower": 2, "pet": 2},
        "docs": ["docs/RUNTIME.md", "docs/RECIPES.md"],
        "required": ["R2API.ContentManagement"],
        "optional": ["R2API.Prefab", "R2API.Networking"],
        "inspect": ["RoR2.MasterSummon", "RoR2.CharacterMaster", "RoR2.DeployableSlot", "RoR2.CharacterAI.BaseAI"],
        "checks": ["ownership and lifetime rules", "pathing/update cost measured with many instances"],
        "avoid": ["per-frame searches of every character"],
        "template": "plugin",
    },
    "projectile": {
        "words": {"projectile": 3, "bullet": 2, "missile": 2, "beam": 2, "blast": 2, "orb": 1},
        "docs": ["docs/RUNTIME.md", "docs/RECIPES.md"],
        "required": ["R2API.ContentManagement"],
        "optional": ["R2API.Prefab", "R2API.Networking"],
        "inspect": ["RoR2.Projectile.ProjectileController", "RoR2.Projectile.ProjectileManager",
                    "RoR2.Projectile.ProjectileGhostController", "RoR2.BulletAttack"],
        "checks": ["ghost/prefab references current for 1.5.0+", "authority on the server only"],
        "avoid": ["loading assets per shot", "network spam for cosmetic effects"],
        "template": "plugin",
    },
    "stage": {
        "words": {"stage": 3, "map": 2, "scene": 3, "environment": 2, "level": 2, "interactable": 2, "biome": 3},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.ContentManagement", "R2API.Stages"],
        "optional": ["R2API.Director"],
        "inspect": ["RoR2.SceneDef", "RoR2.ClassicStageInfo", "R2API.StageRegistration", "R2API.DirectorAPI"],
        "checks": ["scene name and stage def agree", "monsters and interactables registered for the stage"],
        "avoid": ["rebuilding the scene graph every frame"],
        "template": "plugin",
    },
    "procedural": {
        "words": {"procedural": 3, "generated": 2, "geometry": 3, "mesh": 2, "hazard": 2, "modular": 2,
                  "procedurally": 3},
        "docs": ["docs/RUNTIME.md", "docs/RECIPES.md"],
        "required": [],
        "optional": ["R2API.Prefab"],
        "inspect": [],
        "checks": ["mesh and collider cost measured with several instances",
                   "synchronisation only for state other clients must see"],
        "avoid": ["regenerating meshes every frame", "collider-per-vertex", "materials duplicated per instance"],
        "template": "procedural",
    },
    "vfx": {
        "words": {"vfx": 3, "particle": 3, "shader": 3, "effect": 2, "trail": 2, "impact": 1, "aura": 2,
                  "glow": 2, "explosion": 2},
        "docs": ["docs/RUNTIME.md", "docs/RECIPES.md"],
        "required": [],
        "optional": ["R2API.Prefab"],
        "inspect": ["RoR2.EffectComponent", "RoR2.EffectDef", "RoR2.EffectManager"],
        "checks": ["overdraw and particle counts checked in a busy scene", "effect prefabs registered if networked"],
        "avoid": ["unique material per spawned effect", "freezing the game on first spawn to load"],
        "template": "plugin",
    },
    "animation": {
        "words": {"animation": 3, "animator": 3, "rig": 2, "clip": 2, "jiggle": 3, "emote": 2},
        "docs": ["docs/CHARACTER_PIPELINE.md", "docs/RUNTIME.md"],
        "required": [],
        "optional": ["R2API.Skins"],
        "inspect": ["RoR2.CharacterAnimParamAvailability", "RoR2.CharacterDirection", "RoR2.ModelLocator"],
        "checks": ["clips bound to the correct avatar", "animation events verified at runtime"],
        "avoid": ["retargeting at runtime every frame"],
        "template": "plugin",
    },
    "audio": {
        "words": {"audio": 3, "sound": 2, "music": 2, "voice": 2, "wwise": 3, "bank": 2},
        "docs": ["docs/AUDIO.md", "docs/RUNTIME.md"],
        "required": [],
        "optional": [],
        "inspect": ["RoR2.MusicTrackDef", "RoR2.MusicController"],
        "checks": ["route chosen deliberately (Wwise bank vs OS mixer) with its cost stated",
                   "events exist in the shipped map, volume respects the game's SFX slider"],
        "avoid": ["assuming AudioClip/AudioSource works here", "playing sound every frame"],
        "template": "plugin",
    },
    "ui": {
        "words": {"ui": 3, "menu": 3, "hud": 3, "panel": 2, "button": 2, "tooltip": 2, "screen": 1,
                  "main menu": 2, "meter": 3, "overlay": 3, "counter": 2, "display": 1, "minimap": 3},
        "docs": ["docs/RUNTIME.md", "docs/RECIPES.md"],
        "required": [],
        "optional": ["RiskOfOptions"],
        "inspect": ["RoR2.UI.HUD", "RoR2.UI.HudElement"],
        "checks": ["canvas rebuilt only on change", "input works with controller and keyboard"],
        "avoid": ["per-frame layout rebuilds", "blocking the game thread on asset loads"],
        "template": "plugin",
    },
    "networking": {
        "words": {"multiplayer": 3, "network": 3, "host": 2, "client": 2, "sync": 3, "late join": 3, "server": 2,
                  "lobby": 3, "player count": 3, "max players": 3, "networked": 3, "networking": 3},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": [],
        "optional": ["R2API.Networking"],
        "inspect": ["RoR2.NetworkUser", "RoR2.Networking.NetworkManagerSystem", "RoR2.RoR2Application"],
        "checks": ["authority boundary stated per feature", "host and client tested separately",
                   "late join and reconnect tested where supported"],
        "avoid": ["client-authoritative damage or spawns", "replicating unchanged values"],
        "template": "plugin",
    },
    "skin": {
        "words": {"skin": 4, "reskin": 4, "costume": 3, "outfit": 3, "recolor": 3, "retexture": 3, "texture": 2,
                  "model swap": 3, "replace model": 3, "nude": 3, "naked": 3, "lingerie": 3, "clothes": 2,
                  "body shape": 3},
        "docs": ["docs/CHARACTER_PIPELINE.md", "docs/RUNTIME.md", "docs/EXTRACTION.md"],
        "required": ["R2API.Skins"],
        "optional": ["R2API.Language", "R2API.Prefab"],
        "inspect": ["RoR2.SkinDef", "RoR2.SkinDefParams", "RoR2.ModelSkinController", "R2API.Skins"],
        "checks": ["the original renderer list and mesh paths read from the body's own SkinDefParams first",
                   "every renderer, material and mesh replacement seen on the live model, lobby and run",
                   "the replacement mesh uses the same bone order and bind poses as the one it replaces"],
        "avoid": ["SkinDefInfo: obsolete, use SkinDefParamsInfo", "building a whole new survivor for a look change"],
        "template": "plugin",
    },
    "elite": {
        "words": {"elite": 4, "affix": 3, "aspect": 3},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.Elites", "R2API.ContentManagement"],
        "optional": ["R2API.RecalculateStats", "R2API.Director"],
        "inspect": ["RoR2.EliteDef", "RoR2.CombatDirector", "R2API.EliteAPI"],
        "checks": ["elite, its buff and its equipment registered together",
                   "tier chosen from the game's own elite tiers"],
        "avoid": ["editing CombatDirector tiers in place when EliteAPI adds one"],
        "template": "plugin",
    },
    "economy": {
        "words": {"gold": 2, "coin": 3, "chest": 3, "shop": 2, "printer": 3, "drop rate": 3, "price": 2,
                  "cost": 1, "shrine": 3, "money": 2, "teleporter": 2, "interactable": 2},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": [],
        "optional": ["R2API.Director"],
        "inspect": ["RoR2.PurchaseInteraction", "RoR2.ChestBehavior", "RoR2.PickupDropletController",
                    "RoR2.TeleporterInteraction", "RoR2.NetworkUser", "RoR2.CharacterMaster"],
        "checks": ["changes made on the server only", "result compared in a run with and without the mod"],
        "avoid": ["editing drop tables per frame", "changing a shared drop table asset without restoring it"],
        "template": "plugin",
    },
    "artifact": {
        "words": {"artifact": 4, "rule": 2, "ruleset": 2, "mutator": 2},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.ContentManagement"],
        "optional": ["R2API.Language", "R2API.ArtifactCode"],
        "inspect": ["RoR2.ArtifactDef", "RoR2.RunArtifactManager", "R2API.ContentAddition"],
        "checks": ["hooks added when the artifact turns on and removed when it turns off", "both lobby icons set"],
        "avoid": ["leaving the effect active in runs without the artifact"],
        "template": "plugin",
    },
    "difficulty": {
        "words": {"difficulty": 4, "monsoon": 2, "eclipse": 2, "harder": 2, "easier": 2, "scaling": 2},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": ["R2API.Difficulty"],
        "optional": ["R2API.Language", "R2API.RecalculateStats"],
        "inspect": ["RoR2.DifficultyDef", "RoR2.DifficultyCatalog", "RoR2.Run", "R2API.DifficultyAPI"],
        "checks": ["the new difficulty counts as hard mode only when intended (unlocks depend on it)"],
        "avoid": ["changing vanilla difficulty values when a new difficulty would do"],
        "template": "plugin",
    },
    "unlock": {
        "words": {"unlock": 4, "achievement": 4, "challenge": 2, "mastery": 2},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": [],
        "optional": ["R2API.ContentManagement", "R2API.Language"],
        "inspect": ["RoR2.RegisterAchievementAttribute", "RoR2.Achievements.BaseAchievement", "RoR2.UnlockableDef",
                    "RoR2.UserProfile"],
        "checks": ["[assembly: HG.Reflection.SearchableAttribute.OptIn] present, or the attribute is never found",
                   "save profile backed up before testing"],
        "avoid": ["R2API.Unlockable: obsolete since game patch 1.2.3, use the game's [RegisterAchievement]",
                  "writing to the player's save to unlock things"],
        "template": "plugin",
    },
    "publish": {
        "words": {"publish": 4, "thunderstore": 4, "upload": 3, "release": 2, "readme": 2, "changelog": 2,
                  "store page": 3},
        "docs": ["docs/THUNDERSTORE.md"],
        "required": [],
        "optional": [],
        "inspect": [],
        "checks": ["`forge audit`, `forge package` and `forge validate` clean on the final version",
                   "the user uploads the ZIP"],
        "avoid": ["changing files after packaging"],
    },
    "repair": {
        "words": {"fix": 3, "broken": 3, "crash": 3, "error": 2, "exception": 3, "not load": 3,
                  "stopped working": 3, "nullreference": 3, "after update": 2, "not working": 3, "port old": 2,
                  "update my mod": 3},
        "docs": ["docs/RECIPES.md", "docs/RUNTIME.md"],
        "required": [],
        "optional": [],
        "inspect": [],
        "checks": ["first exception in `forge logs` read before any edit",
                   "each type and member in the stack trace checked with `forge inspect`",
                   "`forge audit` run on the mod: it names missing packages and asset addresses the game no longer has"],
        "avoid": ["rewriting code the log does not name"],
    },
}

DOC_ORDER = ["docs/CHARACTER_PIPELINE.md", "docs/SURVIVOR_CHECKLIST.md", "docs/AUDIO.md", "docs/THUNDERSTORE.md",
             "docs/EXTRACTION.md", "docs/RECIPES.md", "docs/RUNTIME.md"]
# Documents several routes share; a category's own document comes before them.
GENERIC_DOCS = {"docs/RECIPES.md", "docs/RUNTIME.md"}


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")):
        return word[:-1]
    return word


def _words(text: str) -> str:
    return " " + " ".join(_singular(word) for word in re.findall(r"[a-z0-9]+", text.lower())) + " "


def classify(text: str) -> list[dict]:
    """Categories that match, best first, each with the words that caused it. Singular and plural are the same word."""
    haystack = _words(text)
    scored = []
    for name, spec in CATEGORIES.items():
        hits = [word for word in spec["words"] if _words(word) in haystack]
        if hits:
            scored.append({"category": name, "score": sum(spec["words"][word] for word in hits), "matched": hits})
    return sorted(scored, key=lambda row: (-row["score"], row["category"]))


def _merge(chosen: list[str], key: str) -> list[str]:
    return list(dict.fromkeys(value for name in chosen for value in CATEGORIES[name][key]))


def plan(text: str) -> dict:
    """One briefing for the whole request: every recognised feature keeps its documents, packages and checks."""
    ranked = classify(text)
    if not ranked:
        return {"request": text, "categories": [], "docs": ["docs/RECIPES.md"], "required": [], "optional": [],
               "inspect": [], "checks": ["no category matched: say what changes in the game (item, survivor, skin, enemy, "
                                         "stage, UI, sound ...) and plan again, or read docs/RECIPES.md"],
               "avoid": ["importing frameworks before the route is chosen"], "matched": {},
               "next": ["forge guide code", 'forge assets "<in-game name>"', "forge symbols <word>"]}
    # A single weak word (score 1) next to a clear match is noise; alone it is the best lead there is.
    chosen = [row["category"] for row in ranked if row["score"] > 1] or [row["category"] for row in ranked]
    docs = _merge(chosen, "docs")
    docs.sort(key=lambda doc: (doc in GENERIC_DOCS, DOC_ORDER.index(doc)))
    required = _merge(chosen, "required")
    template = next((CATEGORIES[name]["template"] for name in chosen if CATEGORIES[name].get("template", "plugin") != "plugin"),
                    None if set(chosen) <= {"publish", "repair"} else "plugin")
    types = _merge(chosen, "inspect")
    steps = ['forge logs', 'forge audit <mod folder>'] if "repair" in chosen else []
    if template:
        steps.append(f"forge new <Name> --author <Team> --template {template}")
    if types:
        steps.append(f"forge inspect {types[0]} --outline")
        steps.append('forge assets "<in-game name>"')
    if chosen == ["publish"]:
        steps += ["forge guide thunderstore", "forge package <Name>", "forge validate <zip>"]
    return {"request": text, "categories": chosen, "docs": docs, "required": required,
            "optional": [dep for dep in _merge(chosen, "optional") if dep not in required], "inspect": types,
            "checks": _merge(chosen, "checks"), "avoid": _merge(chosen, "avoid"),
            "matched": {row["category"]: row["matched"] for row in ranked}, "next": steps}
