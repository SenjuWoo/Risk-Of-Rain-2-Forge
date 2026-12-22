# 1.19.0 — Real asset addresses, readable types, an item template (2026-12-22)

**New**

- `forge assets QUERY [--type TYPE]` reads the asset catalog the game ships and returns exact Addressables addresses with
  type and GUID (about 40,000 of them). In-game English names work: "Mithrix" finds `RoR2/Base/Brother/BrotherBody.prefab`,
  "Soldier's Syringe" its `ItemDef`.
- `forge audit` checks every `"RoR2/..."` address in the source against that catalog and names the right one when the file
  moved. Such a mistake compiles, packages and fails only in the game. Without an installed game it reports `unchecked`.
- `forge inspect TYPE --outline` lists signatures without bodies and marks obsolete members; `--find WORD` narrows it.
  `CharacterBody` goes from 278 KB to 18 KB. `--member` takes a plain name and returns every overload; a wrong name gets
  the close ones.
- `forge inspect` finds the DLL by type, so `R2API.CustomItem` or `UnityEngine.Networking.NetworkBehaviour` work without
  `--assembly`.
- `forge new --template item`: one common item with text and a movement speed effect per stack. It compiles and packages in
  every gate; it has not been run in the game yet.
- MCP bridge: `forge_assets`, and `outline` / `find` on `forge_inspect`.

**Changed**

- `forge plan` recognises skins and reskins, elites, artifacts, difficulties, unlocks, gold and chests, publishing and
  broken mods, reads plurals, and keeps every feature of a crowded request; before, it kept three and dropped the rest. It
  also returns the types to inspect first and the next commands. `docs` lists all documents, the specific ones first; the
  separate `primary_docs`, `additional_docs` and `excluded` fields are gone.
- Item requests are routed to `R2API.Items` and `R2API.Language`; unlock requests are told that `R2API.Unlockable` is
  obsolete.
- The recipes name the inventory calls that replaced `GetItemCount` and `GiveItem`.
- `forge verify` runs tests and template builds side by side only with four or more processors.
- The old validation history file is removed; the changelog and Git keep that record.

