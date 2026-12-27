package mcforall.runtime;

import mcforall.runtime.fx.Effects;
import mcforall.runtime.mixin.ChannelAccessor;
import net.fabricmc.fabric.api.event.registry.RegistryAttribute;
import net.fabricmc.fabric.api.event.registry.RegistryAttributeHolder;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.Connection;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/**
 * Bedrock players on a server where other mods add kinds of creatures. Fabric refuses everybody without the same kinds, and Geyser has none. They may come in when that is all that is in the way,
 * and then do not see those creatures. With blocks or items of another mod Fabric keeps its say: Geyser would show the wrong ones.
 */
public final class Guests {
    private static final int MOST_CHUNKS = 12;           // the most that the settings of a Bedrock server take
    private static Set<EntityType<?>> strange = Set.of();
    private static boolean hides, said;
    private static volatile MinecraftServer here;

    private Guests() {}

    static void at(MinecraftServer server) {
        here = server;
    }

    static void strange(Set<EntityType<?>> types) {
        strange = types;
    }

    /** Whether Fabric need not look any further at who comes in here. Geyser in the server itself talks to it without a network, through a channel of its own. */
    public static boolean letIn(Connection who) {
        if (strange.isEmpty() || !((ChannelAccessor) who).mcforall$channel().getClass().getName().startsWith("org.geysermc.geyser.")) return false;
        //? if >=1.21.4
        List<String> needed = new ArrayList<>();
        for (Registry<?> r : BuiltInRegistries.REGISTRY) {
            RegistryAttributeHolder of = RegistryAttributeHolder.get(r);
            if (r != BuiltInRegistries.ENTITY_TYPE && of.hasAttribute(RegistryAttribute.SYNCED) && of.hasAttribute(RegistryAttribute.MODDED) && !of.hasAttribute(RegistryAttribute.OPTIONAL)) needed.add(r.key().identifier().getPath());
        }
        if (!said) McForAll.LOGGER.info(needed.isEmpty() ? "[MCForAll] Bedrock players do not see the creatures of other mods" : "[MCForAll] Fabric may refuse Bedrock players, because other mods also add to: {}", String.join(", ", needed));
        said = true;
        if (needed.isEmpty()) return hides = true;
        //? end
        return false;
    }

    /**
     * How many chunks around a Bedrock player its game keeps things moving. Geyser always says 4, and what flies or walks further away stands still in its pose there. A Java player gets the number of the
     * server itself, so it is the same here, within what a Bedrock server can say.
     */
    public static int moves(int before) {
        MinecraftServer server = here;
        return server == null ? before : Math.clamp(server.getPlayerList().getSimulationDistance(), before, Math.max(before, MOST_CHUNKS));
    }

    public static boolean hidden(Entity e, ServerPlayer from) {
        return hides && strange.contains(e.getType()) && Effects.other().knows(from);
    }
}
