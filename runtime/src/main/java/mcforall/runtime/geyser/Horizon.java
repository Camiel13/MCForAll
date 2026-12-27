package mcforall.runtime.geyser;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.fx.Scenes;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;
import org.geysermc.geyser.api.GeyserApi;
import org.geysermc.geyser.api.connection.GeyserConnection;
import org.geysermc.geyser.api.entity.data.GeyserEntityDataTypes;
import org.geysermc.geyser.api.entity.type.GeyserEntity;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Bedrock draws no entity beyond about 64 blocks, however large it is. So a large creature that is further away is shown at {@link #EDGE} blocks to whoever looks at it, on the same line of
 * sight and as much smaller as it is nearer: in the picture that is the same. Only that player gets this; the creature itself stays where it is.
 */
final class Horizon {
    static final double EDGE = 56;
    private static final float LARGE = 2;                // blocks high or wide: anything smaller is a few pixels at that distance
    private static final int LOOK = 5;                   // ticks between two looks at whether something is in the way
    private static final int SETTLES = 3;                // ticks in which the game may still tell how far it went, against the place that we gave

    /** What a player was told last about one creature. */
    private static final class Shown {
        GeyserEntity entity;                             // another one when it came into view again: that has its real size
        boolean near;
        int back;
        float scale;
        boolean free;
        long looked = Long.MIN_VALUE;
    }

    private final Map<UUID, Map<Integer, Shown>> shown = new HashMap<>();

    /** How much smaller and nearer: 1 within the edge. */
    static double share(Vec3 eye, Vec3 middle) {
        double far = eye.distanceTo(middle);
        return far <= EDGE ? 1 : EDGE / far;
    }

    /** Where the feet come: everything goes towards the eye by the same share. */
    static Vec3 nearer(Vec3 eye, Vec3 feet, double share) {
        return eye.add(feet.subtract(eye).scale(share));
    }

    /** Once per tick, after the game sent its own places. */
    void tick(ServerLevel level, Iterable<Integer> creatures) {
        for (GeyserConnection connection : GeyserApi.api().onlineConnections()) {
            ServerPlayer player = connection.javaUuid() == null ? null : level.getServer().getPlayerList().getPlayer(connection.javaUuid());
            if (player == null || player.level() != level) continue;
            Vec3 eye = null;
            for (int id : creatures) {
                if (!(level.getEntity(id) instanceof CarriedMob m)) continue;
                Map<Integer, Shown> mine = shown.get(player.getUUID());
                Shown s = mine == null ? null : mine.get(id);
                if (s == null && player.distanceToSqr(m) < (EDGE - 8) * (EDGE - 8) && Scenes.view(player).at().distanceToSqr(m.position()) < (EDGE - 8) * (EDGE - 8)) continue;
                if (Math.max(m.getBbHeight(), m.getBbWidth() + 2 * m.definition().span() * m.getScale()) < LARGE) continue;      // with its wings
                GeyserEntity entity = connection.entities().byJavaId(id);
                if (entity == null) {
                    if (mine != null) mine.remove(id);
                    continue;
                }
                if (eye == null) eye = Scenes.view(player).at();
                Vec3 middle = m.getBoundingBox().getCenter();
                double share = m.isPassenger() || m.isVehicle() || !m.isAlive() && s == null ? 1 : share(eye, middle);
                if (s == null) {
                    if (share == 1) continue;
                    shown.computeIfAbsent(player.getUUID(), u -> new HashMap<>()).put(id, s = new Shown());
                }
                if (s.entity != entity) {
                    s.entity = entity;
                    s.near = false;
                }
                long now = level.getGameTime();
                if (share < 1 && (s.looked == Long.MIN_VALUE || now - s.looked >= LOOK)) {
                    s.looked = now + Math.floorMod(id, 2);       // not all of them in the same tick
                    s.free = free(level, player, eye, middle) && free(level, player, eye, middle.subtract(0, m.getBbHeight() * 0.3, 0));
                }
                if (share == 1 || !s.free) {
                    if (s.near) {                                // back to what it really is
                        entity.override(GeyserEntityDataTypes.SCALE, null);
                        s.back = SETTLES;
                    }
                    s.near = false;
                    if (s.back-- > 0) send(player, m, m.position());
                    else if (share == 1) shown.get(player.getUUID()).remove(id);
                    continue;
                }
                // Every tick, because the game goes on telling where it is and how far it went, from its own tick on
                send(player, m, nearer(eye, m.position(), share));
                float scale = (float) (m.getScale() * share);
                if (!s.near || Math.abs(scale - s.scale) > s.scale * 0.005f) entity.override(GeyserEntityDataTypes.SCALE, s.scale = scale);
                s.near = true;
            }
        }
        if (level.getGameTime() % 200 == 0) shown.keySet().removeIf(u -> level.getServer().getPlayerList().getPlayer(u) == null);
    }

    private static boolean free(ServerLevel level, ServerPlayer player, Vec3 eye, Vec3 to) {
        Vec3 way = to.subtract(eye);
        int steps = (int) Math.ceil(way.length() / 8);
        for (int i = 0; i <= steps; i++) if (!level.isLoaded(BlockPos.containing(eye.add(way.scale((double) i / steps))))) return false;    // looking there would load it
        return level.clip(new ClipContext(eye, to, ClipContext.Block.VISUAL, ClipContext.Fluid.NONE, player)).getType() == HitResult.Type.MISS;
    }

    /** The packet with a place, and not the one of a teleport: from that Geyser makes a step, which it adds to the one that it is still taking, and then the creature runs on for ever. */
    private static void send(ServerPlayer player, CarriedMob m, Vec3 at) {
        //? if <1.21.2
        //~ player.connection.send(new net.minecraft.network.protocol.game.ClientboundTeleportEntityPacket(m));
        //? else if >=26.3
        //~ player.connection.send(net.minecraft.network.protocol.game.ClientboundEntityPositionSyncPacket.of(m, net.minecraft.world.entity.PositionPath.of(at)));
        //? else
        player.connection.send(new net.minecraft.network.protocol.game.ClientboundEntityPositionSyncPacket(m.getId(), new net.minecraft.world.entity.PositionMoveRotation(at, Vec3.ZERO, m.getYRot(), m.getXRot()), m.onGround()));
        //? end
    }
}
