// One common (white) item: +5% movement speed per stack, through R2API.Items and R2API.RecalculateStats.
// Evidence: compiles against the pinned references; the asset addresses are in the game's own catalog. Not yet seen
// in game: test the pickup, the stack count and a host with a client before publishing.
using BepInEx;
using R2API;
using RoR2;
using UnityEngine;
using UnityEngine.AddressableAssets;

namespace @__NAME__;

[BepInPlugin(PluginGuid, PluginName, PluginVersion)]
[BepInDependency(ItemAPI.PluginGUID)]
[BepInDependency(LanguageAPI.PluginGUID)]
[BepInDependency(RecalculateStatsAPI.PluginGUID)]
public sealed class Plugin : BaseUnityPlugin
{
    public const string PluginGuid = "__GUID__";
    public const string PluginName = "__NAME__";
    public const string PluginVersion = "1.0.0";

    private const float SpeedPerStack = 0.05f;
    private const string Token = "__TOKEN___ITEM";
    private static ItemDef item;

    private void Awake()
    {
        // Placeholder art from the game itself (find others with `forge assets`); replace both with your own.
        var icon = Addressables.LoadAssetAsync<Sprite>("RoR2/Base/Common/MiscIcons/texMysteryIcon.png").WaitForCompletion();
        var model = Addressables.LoadAssetAsync<GameObject>("RoR2/Base/Mystery/PickupMystery.prefab").WaitForCompletion();

        // The numbers in the text come from the constant the effect uses, so a rebalance cannot make them lie.
        LanguageAPI.Add(Token + "_NAME", "__NAME__");
        LanguageAPI.Add(Token + "_PICKUP", "Move faster.");
        LanguageAPI.Add(Token + "_DESC", $"Increases <style=cIsUtility>movement speed</style> by <style=cIsUtility>{SpeedPerStack:P0}</style> <style=cStack>(+{SpeedPerStack:P0} per stack)</style>.");
        LanguageAPI.Add(Token + "_LORE", "");

        // This constructor loads the tier asset itself. ItemDef.tier cannot be set here: its setter asks
        // ItemTierCatalog, which is still empty while plugins wake up.
        var custom = new CustomItem("__TOKEN__", Token + "_NAME", Token + "_DESC", Token + "_LORE", Token + "_PICKUP",
            icon, model, ItemTier.Tier1, new[] { ItemTag.Utility, ItemTag.CanBeTemporary },
            canRemove: true, hidden: false, unlockableDef: null, itemDisplayRules: new ItemDisplayRuleDict());
        if (!ItemAPI.Add(custom))
        {
            Logger.LogError("The item was refused; see the R2API lines above.");
            return;
        }
        item = custom.ItemDef;
        RecalculateStatsAPI.GetStatCoefficients += ApplyStats;
    }

    private static void ApplyStats(CharacterBody body, RecalculateStatsAPI.StatHookEventArgs args)
    {
        if (!body.inventory)
            return;
        // GetItemCount is obsolete: Effective also counts temporary, rented and channeled stacks.
        args.moveSpeedMultAdd += SpeedPerStack * body.inventory.GetItemCountEffective(item);
    }

    private void OnDestroy()
    {
        RecalculateStatsAPI.GetStatCoefficients -= ApplyStats;
    }
}
