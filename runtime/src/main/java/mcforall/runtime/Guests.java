package mcforall.runtime;

import mcforall.runtime.fx.Effects;
import mcforall.runtime.mixin.ChannelAccessor;
import net.fabricmc.fabric.api.event.registry.RegistryAttribute;
import net.fabricmc.fabric.api.event.registry.RegistryAttributeHolder;
import net.minecraft.core.Registry;
import net.minecraft.core.particles.ColorParticleOption;
import net.minecraft.core.particles.ParticleOptions;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.Connection;
import net.minecraft.network.protocol.game.ClientboundRemoveEntitiesPacket;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.AreaEffectCloud;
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
    private static final int PUFFS = 4;                  // ticks between those of a cloud
    private static final double CLOUD_SEEN = 64;         // blocks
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
        return (hides && strange.contains(e.getType()) || bare(e)) && Effects.other().knows(from);
    }

    /** Geyser can give a cloud on the ground a color but no other particle, so that of dragon's breath was made of blue curls. Those players get its particles one by one, as the game of Java makes them itself. */
    private static boolean bare(Entity e) {
        return e instanceof AreaEffectCloud c && !(c.getParticle() instanceof ColorParticleOption);
    }

    /** A moment in the life of a cloud. */
    public static void cloud(AreaEffectCloud cloud) {
        if (!(cloud.level() instanceof ServerLevel level) || cloud.tickCount > 1 && cloud.tickCount % PUFFS != 0 || !bare(cloud)) return;
        double wide = cloud.getRadius();
        for (ServerPlayer player : level.players()) {
            if (player.distanceToSqr(cloud) > CLOUD_SEEN * CLOUD_SEEN || !Effects.other().knows(player)) continue;
            if (cloud.tickCount <= 1) player.connection.send(new ClientboundRemoveEntitiesPacket(cloud.getId()));        // a command gives it its particle just after it came, and then they know it already
            ParticleOptions particle = cloud.getParticle();
            level.sendParticles(player, particle, false, false, cloud.getX(), cloud.getY() + 0.15, cloud.getZ(), Math.clamp(Math.round(wide * wide), 1, 16), wide * 0.45, 0.05, wide * 0.45, 0.01);
        }
    }
}
