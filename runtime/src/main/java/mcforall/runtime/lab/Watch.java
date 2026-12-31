package mcforall.runtime.lab;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import mcforall.runtime.behavior.Attack;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.core.BlockPos;
import net.minecraft.network.protocol.game.ClientboundPlayerInfoRemovePacket;
import net.minecraft.network.protocol.game.ClientboundPlayerInfoUpdatePacket;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.phys.shapes.VoxelShape;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * For the test lab: writes down what creatures do, every tick, while one {@link Walker} or more go around them. The lab reads that and says how they behave ({@code mcfa lab behave}).
 */
public final class Watch {
    /** Tag of what the viewer looks from: it goes along with what is watched. */
    private static final String EYE = "mcfa_eye";
    private static final int LIMBS = 4;                    // ticks between two looks at its limbs

    private static List<CarriedMob> watched = List.of();
    private static List<Walker> walkers = List.of();
    private static Walker walker;                          // the first of them, or null
    private static BufferedWriter out;
    private static int tick, seen;
    private static double limbs;

    private Watch() {}

    public static void register() {
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (out != null) write(server);
        });
    }

    public static void land(ServerLevel level, String kind, int floor, int radius, int seed) {
        Land.make(level, kind, floor, radius, seed);
    }

    /** Begins to write to this file. {@code fight}: with somebody to fight, who is there at once and whom they are angry at. {@code armed}: who hits back. {@code players}: how many of those there are. */
    public static void begin(ServerLevel level, List<CarriedMob> mobs, Path file, int radius, int seed, boolean fight, boolean armed, int players) throws IOException {
        end(level.getServer());
        Files.createDirectories(file.toAbsolutePath().getParent());
        out = Files.newBufferedWriter(file);
        watched = List.copyOf(mobs);
        tick = 0;
        if (!fight) return;
        List<Walker> all = new ArrayList<>();
        for (int k = 0; k < Math.clamp(players, 1, 16); k++) {
            Walker w = new Walker(level, watched.getFirst(), radius, seed, armed, k);
            // All around, the first one straight ahead
            double turn = 2 * Math.PI * k / players, far = Math.min(12, radius * 0.6), x = 0.5 + Math.sin(turn) * far, z = 0.5 + (int) (Math.cos(turn) * far);
            w.snapTo(x, level.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, (int) Math.floor(x), (int) Math.floor(z)), z, 180, 0);
            level.getServer().getPlayerList().broadcastAll(ClientboundPlayerInfoUpdatePacket.createPlayerInitializing(List.of(w)));
            level.addNewPlayer(w);
            all.add(w);
        }
        walkers = List.copyOf(all);
        walker = all.getFirst();
    }

    /** Stops. Returns how often each of the walkers was hit, and for how much. */
    public static String end(MinecraftServer server) {
        String said = String.join("; ", walkers.stream().map(w -> w.hits + " hits, " + String.format(Locale.ROOT, "%.0f", w.damage) + " damage").toList());
        try {
            if (out != null) out.close();
        } catch (IOException e) {
            McForAll.LOGGER.error("[MCForAll] what was watched cannot be written", e);
        }
        for (Walker w : walkers) {
            ((ServerLevel) w.level()).removePlayerImmediately(w, Entity.RemovalReason.DISCARDED);
            server.getPlayerList().broadcastAll(new ClientboundPlayerInfoRemovePacket(List.of(w.getUUID())));
        }
        out = null;
        walkers = List.of();
        walker = null;
        watched = List.of();
        return said;
    }

    private static void write(MinecraftServer server) {
        tick++;
        try {
            for (int i = 0; i < watched.size(); i++) {
                CarriedMob m = watched.get(i);
                if (m.isRemoved()) continue;
                m.setNoActionTime(0);                        // the game lets nobody stroll without a player near, and does not count ours
                // Whom nothing makes angry by itself is hit once in a while
                if (walker != null && m.getTarget() == null && m.fights() && tick % 40 == 20) m.setLastHurtByMob(walker);
                out.write(line(m, i));
                out.newLine();
            }
            if (tick % 20 == 0 || server.tickRateManager().tickrate() <= 20) out.flush();       // who looks at one moment has to read that one
        } catch (IOException e) {
            McForAll.LOGGER.error("[MCForAll] what is watched cannot be written", e);
            end(server);
            return;
        }
        if (!watched.isEmpty()) eye(watched.getFirst());
    }

    /**
     * tick, which one, x, y, z, yaw of the body, on the ground, in the air by itself, swimming, its body in a block, share of its limbs in a block, an attack that goes on, whether one fits now,
     * whether it has an enemy, x, y, z of the walker, whether it sees them, whether it is on its way, height above the ground, its clip, hits so far, what its mind says that it does, which of the walkers is its enemy or -1, and
     * the hits and the damage of each of them; and for the first of them its {@link #pose}
     */
    private static String line(CarriedMob m, int i) {
        LivingEntity t = m.getTarget();
        Attack on = m.attacks().stream().filter(a -> a.running(m)).findFirst().orElse(null);
        boolean fits = walker != null && m.attacks().stream().anyMatch(a -> a.open(m) && a.fits(m, walker));
        AABB body = m.getBoundingBox().deflate(0.1);
        if (tick % LIMBS == 1 || i > 0 && seen != i) limbs = limbs(m);
        seen = i;
        Vec3 w = walker == null ? m.position() : walker.position();
        int below = m.level().getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, m.getBlockX(), m.getBlockZ());
        boolean goes = m.flight() != null && m.flight().airborne() ? m.flight().goes() : m.swimming() ? !m.swim().arrived() : !m.getNavigation().isDone();
        String said = String.format(Locale.ROOT, "[%d,%d,%.3f,%.3f,%.3f,%.2f,%d,%d,%d,%d,%.3f,%s,%d,%d,%.3f,%.3f,%.3f,%d,%d,%.2f,%s,%d,%s", tick, i, m.getX(), m.getY(), m.getZ(), m.yBodyRot,
                bit(m.onGround()), bit(m.flight() != null && m.flight().airborne()), bit(m.swimming()), bit(!m.level().noCollision(m, body)), limbs, text(on == null ? null : on.clip()), bit(fits),
                bit(t != null), w.x, w.y, w.z, bit(walker == null || m.hasLineOfSight(walker)), bit(goes), m.getY() - below, text(m.action()), walker == null ? 0 : walker.hits, new com.google.gson.Gson().toJson(mcforall.runtime.behavior.Mind.note(m)));
        String each = String.join(",", walkers.stream().map(o -> "[" + o.hits + "," + String.format(Locale.ROOT, "%.1f", o.damage) + "]").toList());
        return said + "," + (t instanceof Walker o ? walkers.indexOf(o) : -1) + ",[" + each + "]" + (i == 0 ? "," + pose(m) : "") + "]";
    }

    /** The looping clip under what it does, how far it leans to its right and how far its nose is up, and of every bone the degrees that it is turned and the pixels that it is moved. */
    private static String pose(CarriedMob m) {
        mcforall.runtime.rig.Pose pose = m.pose();
        mcforall.runtime.rig.Sway sway = m.sway();
        int base = m.clipState().base();
        StringBuilder all = new StringBuilder(base < 0 ? "null" : text(m.definition().clips().get(base).name()));
        all.append(String.format(Locale.ROOT, ",%.2f,%.2f,[", sway == null ? 0 : sway.roll(), sway == null ? 0 : sway.pitch()));
        for (int k = 0, n = 0; k < pose.values.length; k++) {
            if (k % mcforall.runtime.rig.Rig.CHANNELS >= 6) continue;
            all.append(n++ == 0 ? "" : ",").append(Math.round(pose.values[k] * 100) / 100f);
        }
        return all.append("]").toString();
    }

    private static int bit(boolean b) {
        return b ? 1 : 0;
    }

    private static String text(String s) {
        return s == null ? "null" : '"' + s + '"';
    }

    /** The share of its bones that stick in a block. What lies on the ground does not count. */
    private static double limbs(CarriedMob m) {
        List<Vec3> all = m.bones();
        int in = 0;
        for (Vec3 at : all) {
            if (at.y < m.getY() + 0.4) continue;
            BlockPos p = BlockPos.containing(at);
            VoxelShape shape = m.level().getBlockState(p).getCollisionShape(m.level(), p);
            if (!shape.isEmpty() && shape.bounds().move(p.getX(), p.getY(), p.getZ()).contains(at)) in++;
        }
        return all.isEmpty() ? 0 : (double) in / all.size();
    }

    /** The viewer sees both of them, from the side and a little from above. */
    private static void eye(CarriedMob m) {
        for (Entity e : m.level().getEntities((Entity) null, new AABB(m.position(), m.position()).inflate(200), x -> x.entityTags().contains(EYE))) {
            Vec3 a = m.getBoundingBox().getCenter(), b = walker == null ? a : walker.position().add(0, 1, 0), middle = a.scale(0.6).add(b.scale(0.4));
            double far = 5 + m.getBbHeight() * 1.5 + a.distanceTo(b) * 0.75, turn = Math.toRadians(35);
            Vec3 want = middle.add(Math.sin(turn) * far, far * 0.42, -Math.cos(turn) * far);
            int top = m.level().getHeight(Heightmap.Types.MOTION_BLOCKING, (int) Math.floor(want.x), (int) Math.floor(want.z));
            want = new Vec3(want.x, Math.max(want.y, top + 1.5), want.z);
            Vec3 at = tick <= 1 ? want : e.position().add(want.subtract(e.position()).scale(0.1)), look = middle.subtract(at);
            e.snapTo(at.x, at.y, at.z, (float) Math.toDegrees(Math.atan2(-look.x, look.z)), (float) -Math.toDegrees(Math.atan2(look.y, look.horizontalDistance())));
        }
    }
}
