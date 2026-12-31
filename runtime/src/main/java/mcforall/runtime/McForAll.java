package mcforall.runtime;

import com.mojang.serialization.Codec;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.FogZones;
import mcforall.runtime.geyser.GeyserBridge;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.attachment.v1.AttachmentRegistry;
import net.fabricmc.fabric.api.attachment.v1.AttachmentSyncPredicate;
import net.fabricmc.fabric.api.attachment.v1.AttachmentType;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.resources.Identifier;
import net.minecraft.util.ExtraCodecs;
import org.joml.Quaternionf;
import org.joml.Quaternionfc;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.List;

public final class McForAll implements ModInitializer {
    public static final Logger LOGGER = LoggerFactory.getLogger("mcforall");

    /** The clip an entity plays: saved with the world and sent to Java clients that have this mod. */
    public static final AttachmentType<ClipState> CLIP = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "clip"),
            b -> b.persistent(ClipState.CODEC).syncWith(ClipState.STREAM_CODEC, AttachmentSyncPredicate.all()));

    /** Active entity visibility flags (sorted): saved with the world and sent to Java clients that have this mod. */
    public static final AttachmentType<List<String>> FLAGS = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "flags"),
            b -> b.persistent(Codec.STRING.listOf())
                    .syncWith(ByteBufCodecs.STRING_UTF8.apply(ByteBufCodecs.list()), AttachmentSyncPredicate.all()));

    /** The scenery that a chunk was looked at for: old land gets it once. */
    static final AttachmentType<List<String>> SCATTERED = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "scattered"), b -> b.persistent(Codec.STRING.listOf()));

    /** Which of its variants it is. */
    public static final AttachmentType<Integer> VARIANT = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "variant"),
            b -> b.persistent(Codec.INT).syncWith(ByteBufCodecs.VAR_INT, AttachmentSyncPredicate.all()));

    /** Whom it holds, for Java clients that have this mod. */
    public static final AttachmentType<Held> HELD = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "held"), b -> b.syncWith(Held.STREAM_CODEC, AttachmentSyncPredicate.all()));

    /** Whom a crystal of the End feeds, for Java clients that have this mod: the game itself only knows a block where its beam ends. */
    public static final AttachmentType<Held> FEEDS = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "feeds"), b -> b.syncWith(Held.STREAM_CODEC, AttachmentSyncPredicate.all()));

    /** How something with free physics lies: saved with the world. While it moves, Java clients hear it together with its place, see {@link mcforall.runtime.fx.PlacesPayload}. */
    public static final AttachmentType<Quaternionfc> TURN = AttachmentRegistry.create(
            Identifier.fromNamespaceAndPath("mcforall", "turn"),
            b -> b.persistent(ExtraCodecs.QUATERNIONF_COMPONENTS.xmap(q -> q, Quaternionf::new))
                    .syncWith(ByteBufCodecs.QUATERNIONF.map(q -> q, Quaternionf::new), (target, player) -> !(target instanceof CarriedMob m && m.moves())));

    @Override
    public void onInitialize() {
        CarriedTypes.registerAll();
        OwnBlocks.register();
        Spawns.register();
        PlacingItem.register();
        Statuses.register();
        OwnItems.register();
        Rules.register();
        Boards.register();
        Menus.register();
        Music.register();
        Advances.register();
        Loot.register();
        mcforall.runtime.behavior.Market.read().run();
        Effects.register();
        Live.register();
        FogZones.register();
        LOGGER.info("[MCForAll] {} entities: {}, {} items: {}, {} effects: {}", CarriedTypes.all().size(),
                CarriedTypes.all().values().stream().map(d -> d.id().toString()).toList(), OwnItems.open().size(), OwnItems.open(), Effects.all().size(), Effects.all().keySet());
        CommandRegistrationCallback.EVENT.register((dispatcher, access, environment) -> McfaCommand.register(dispatcher));
        ServerLifecycleEvents.SERVER_STARTING.register(server -> {
            CarriedTypes.allowClientsWithoutFabric();
            OwnBlocks.allowBedrock();
            Spawns.check(server);
            if (FabricLoader.getInstance().isModLoaded("geyser-fabric")) startGeyser();
        });
        ServerLifecycleEvents.SERVER_STARTED.register(Runs::check);
        ServerLifecycleEvents.SERVER_STARTED.register(Guests::at);
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> {
            Guests.at(null);
            mcforall.runtime.behavior.Talk.end();
        });
        ServerLifecycleEvents.SERVER_STARTED.register(server -> Scores.begin(server));
    }

    private static void startGeyser() {
        try {
            Class.forName("org.geysermc.geyser.api.event.lifecycle.GeyserDefineEntitiesEvent");
        } catch (ClassNotFoundException e) {
            LOGGER.warn("[MCForAll] This Geyser cannot show creatures of mods, so Bedrock players will not see them. Java players do. It works from Minecraft 26.2 on, with the Geyser for that version (2.11.3 or newer).");
            return;
        }
        GeyserBridge.start();
    }
}
