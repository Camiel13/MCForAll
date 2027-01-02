package mcforall.runtime.lab;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import mcforall.runtime.OwnItems;
import mcforall.runtime.behavior.Attack;
import net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerEntityEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ClientboundPlayerInfoRemovePacket;
import net.minecraft.network.protocol.game.ClientboundPlayerInfoUpdatePacket;
import net.minecraft.server.MinecraftServer;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.phys.shapes.VoxelShape;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.UUID;

/**
 * For the test lab: writes down what creatures do, every tick, while one {@link Walker} or more go around them. The lab reads that and says how they behave ({@code mcfa lab behave}).
 */
public final class Watch {
    /** Tag of what the viewer looks from: it goes along with what is watched. */
    private static final String EYE = "mcfa_eye";
    private static final int LIMBS = 4;                    // ticks between two looks at its limbs

    private static List<CarriedMob> watched = List.of();
    private static List<Walker> walkers = List.of();
    private static ServerPlayer walker;                    // whom it fights: the first of them, or the guest, or null
    private static boolean angry;                          // somebody is to fight
    private static final Map<UUID, Map<String, Integer>> NUMBERS = new HashMap<>();
    private static final Map<UUID, Set<String>> FLAGS = new HashMap<>();
    private static final List<Entity> uninvited = new ArrayList<>();
    private static BufferedWriter out;
    private static int tick, seen;
    private static double limbs;

    private Watch() {}

    public static void register() {
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (out != null) write(server);
        });
        ServerLivingEntityEvents.AFTER_DAMAGE.register((who, source, before, taken, blocked) -> hurt(who, source, before, taken));
        ServerLivingEntityEvents.AFTER_DEATH.register((who, source) -> {
            if (out == null || name(who) == null) return;
            if (!(who instanceof Walker)) hurt(who, source, 0, 0);
            died(who, source);
        });
        ServerEntityEvents.ENTITY_LOAD.register((e, level) -> moves("came", e));
        ServerEntityEvents.ENTITY_UNLOAD.register((e, level) -> moves("gone", e));
    }

    /** How a player or a creature is called in what is written, or null for who is not watched. */
    private static String name(Entity e) {
        if (e instanceof Walker w) return "player " + Math.max(0, walkers.indexOf(w));
        if (e != null && e == walker) return "player 0";
        int i = e instanceof CarriedMob m ? watched.indexOf(m) : -1;
        return i < 0 ? null : "creature " + i;
    }

    /** Somebody lost health. {@code before}: how hard the blow was before armor and the like. */
    static void hurt(LivingEntity who, DamageSource source, float before, float taken) {
        String name = out == null ? null : name(who);
        if (name == null) return;
        JsonObject o = event("hurt");
        o.addProperty("who", name);
        by(o, source);
        o.addProperty("amount", round(before));
        o.addProperty("lost", round(taken));
        o.addProperty("left", round(who.getHealth()));
        tell(o);
    }

    static void died(LivingEntity who, DamageSource source) {
        if (out == null) return;
        JsonObject o = event("died");
        o.addProperty("who", name(who));
        by(o, source);
        tell(o);
    }

    private static void by(JsonObject o, DamageSource source) {
        Entity by = source.getEntity() == null ? source.getDirectEntity() : source.getEntity();
        o.addProperty("by", by == null ? null : name(by) != null ? name(by) : BuiltInRegistries.ENTITY_TYPE.getKey(by.getType()).toString());
        o.addProperty("kind", source.typeHolder().getRegisteredName());
    }

    private static void moves(String what, Entity e) {
        if (out == null || e instanceof ServerPlayer || e instanceof mcforall.runtime.BodyPart || walker != null && e.level() != walker.level()) return;
        if (what.equals("came") && theirs(e)) {
            uninvited.add(e);
            return;
        }
        if (uninvited.contains(e)) return;
        JsonObject o = event(what);
        o.addProperty("type", BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).toString());
        if (e instanceof ItemEntity i) {
            ItemStack stack = i.getItem();
            OwnItems.Kind own = OwnItems.kind(stack);
            o.addProperty("item", own == null ? BuiltInRegistries.ITEM.getKey(stack.getItem()).toString() : own.id().toString());
            o.addProperty("count", stack.getCount());
        }
        o.add("at", at(e.position()));
        tell(o);
    }

    /** An effect of a mod begins. */
    public static void effect(Identifier id, Vec3 at) {
        if (out == null) return;
        JsonObject o = event("effect");
        o.addProperty("id", id.toString());
        o.add("at", at(at));
        tell(o);
    }

    /** Whether the game put this dragon in the End by itself: the one that is watched is already there, and there is only one. */
    private static boolean theirs(Entity e) {
        return e.level().dimension() == net.minecraft.world.level.Level.END && e.position().distanceTo(new Vec3(0, 128, 0)) < 3 && !(e instanceof CarriedMob m && watched.contains(m))
                && (e instanceof net.minecraft.world.entity.boss.enderdragon.EnderDragon || e instanceof CarriedMob o && o.definition().replaces() != null);
    }

    private static JsonObject event(String what) {
        JsonObject o = new JsonObject();
        o.addProperty("tick", tick);
        o.addProperty("what", what);
        return o;
    }

    private static JsonArray at(Vec3 v) {
        JsonArray at = new JsonArray();
        for (double d : new double[]{v.x, v.y, v.z}) at.add(Math.round(d * 100) / 100.0);
        return at;
    }

    private static float round(float v) {
        return Math.round(v * 100) / 100f;
    }

    private static void tell(JsonObject o) {
        try {
            out.write(o.toString());
            out.newLine();
        } catch (IOException e) {
            McForAll.LOGGER.error("[MCForAll] what is watched cannot be written", e);
        }
    }

    /** What a creature remembers, when it is another than a tick ago. */
    private static void changes(CarriedMob m, int i) {
        Map<String, Integer> numbers = m.memory().own(), before = NUMBERS.put(m.getUUID(), numbers);
        Set<String> flags = Set.copyOf(m.flags()), had = FLAGS.put(m.getUUID(), flags);
        for (String n : new TreeSet<>(numbers.keySet())) {
            if (before != null && !numbers.get(n).equals(before.getOrDefault(n, 0))) change(i, "number", n, numbers.get(n));
        }
        if (had == null || had.equals(flags)) return;
        TreeSet<String> all = new TreeSet<>(had);
        all.addAll(flags);
        for (String f : all) if (had.contains(f) != flags.contains(f)) change(i, "flag", f, flags.contains(f) ? 1 : 0);
    }

    private static void change(int i, String what, String name, int value) {
        JsonObject o = event(what);
        o.addProperty("who", "creature " + i);
        o.addProperty("name", name);
        o.addProperty("value", value);
        tell(o);
    }

    public static void land(ServerLevel level, String kind, int floor, int radius, int seed) {
        Land.make(level, kind, floor, radius, seed);
    }

    /**
     * How a recording goes. {@code players}: how many of those there are who are not real; 0 with {@code guest}, whom the lab plays itself. {@code way}: what they do: "mix", "stand", "circle" or "run".
     * {@code armed}: they hit back. {@code armor}, {@code tough}: what they wear, as the numbers of the game. {@code first}: where the first of them stands, or null for before the creature.
     */
    public record Scene(int radius, int seed, boolean fight, boolean armed, boolean guest, int players, String way, float armor, float tough, Vec3 first) {}

    /** Begins to write to this file. In a fight somebody is there at once whom they are angry at. */
    public static void begin(ServerLevel level, List<CarriedMob> mobs, Path file, Scene scene) throws IOException {
        end(level.getServer());
        Files.createDirectories(file.toAbsolutePath().getParent());
        out = Files.newBufferedWriter(file);
        watched = List.copyOf(mobs);
        tick = 0;
        angry = scene.fight;
        level.getRandom().setSeed(scene.seed);
        for (int i = 0; i < mobs.size(); i++) mobs.get(i).getRandom().setSeed(scene.seed * 31L + i);      // the same dice every time
        for (CarriedMob m : mobs) changes(m, 0);
        if (scene.guest) walker = Guest.here() != null ? Guest.here() : level.getRandomPlayer();
        if (!scene.fight || scene.guest) return;
        List<Walker> all = new ArrayList<>();
        int players = Math.clamp(scene.players, 1, 16);
        for (int k = 0; k < players; k++) {
            Walker w = new Walker(level, watched.getFirst(), scene, k);
            // All around, the first one straight ahead
            double turn = 2 * Math.PI * k / players, far = Math.min(12, scene.radius * 0.6), x = 0.5 + Math.sin(turn) * far, z = 0.5 + (int) (Math.cos(turn) * far);
            if (scene.first != null) {
                x = scene.first.x + k % 4 * 1.5;
                z = scene.first.z + (k / 4) * 1.5;
            }
            int ground = level.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, (int) Math.floor(x), (int) Math.floor(z));
            w.snapTo(x, scene.first == null ? ground : Math.max(ground, scene.first.y), z, 180, 0);
            level.getServer().getPlayerList().broadcastAll(ClientboundPlayerInfoUpdatePacket.createPlayerInitializing(List.of(w)));
            level.addNewPlayer(w);
            all.add(w);
        }
        walkers = List.copyOf(all);
        walker = all.getFirst();
    }

    /** Stops. Returns how often each of the walkers was hit, and for how much. */
    public static String end(MinecraftServer server) {
        NUMBERS.clear();
        FLAGS.clear();
        uninvited.clear();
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

    /** Everybody here but players is gone at once: nobody dies, drops something or falls apart. */
    public static int clear(ServerLevel level, Vec3 at, double radius) {
        List<Entity> all = around(level, at, radius);
        all.forEach(e -> mcforall.runtime.EndFight.finish(e, level));
        all = around(level, at, radius);                   // with what the end of that fight gave
        all.forEach(Entity::discard);
        return all.size();
    }

    private static List<Entity> around(ServerLevel level, Vec3 at, double radius) {
        List<Entity> all = new ArrayList<>();
        for (Entity e : level.getAllEntities()) if (e != null && !(e instanceof net.minecraft.world.entity.player.Player) && e.position().distanceTo(at) <= radius) all.add(e);
        return all;
    }

    /** How many ticks it has written, which can be read from then on. */
    public static int tick() {
        try {
            if (out != null) out.flush();
        } catch (IOException e) {
            McForAll.LOGGER.error("[MCForAll] what is watched cannot be written", e);
        }
        return tick;
    }

    private static void write(MinecraftServer server) {
        tick++;
        uninvited.removeIf(Entity::isRemoved);
        List.copyOf(uninvited).forEach(Entity::discard);
        try {
            for (int i = 0; i < watched.size(); i++) {
                CarriedMob m = watched.get(i);
                if (m.isRemoved()) continue;
                m.setNoActionTime(0);                        // the game lets nobody stroll without a player near, and does not count ours
                // Whom nothing makes angry by itself is hit once in a while
                if (angry && walker != null && m.getTarget() == null && m.fights() && tick % 40 == 20) m.setLastHurtByMob(walker);
                changes(m, i);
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
     * whether it has an enemy, x, y, z of the walker, whether it sees them, whether it is on its way, height above the ground, its clip, hits so far, what its mind says that it does, which of the walkers is its enemy or -1,
     * of each of them the hits, the damage, the health and the place, and its own health; and for the first of them its {@link #pose}. What happens in between stands on lines of its own, see {@link #tell}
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
                bit(t != null), w.x, w.y, w.z, bit(walker == null || m.hasLineOfSight(walker)), bit(goes), m.getY() - below, text(m.action()), walkers.isEmpty() ? 0 : walkers.getFirst().hits, new com.google.gson.Gson().toJson(mcforall.runtime.behavior.Mind.note(m)));
        String each = String.join(",", walkers.stream().map(o -> String.format(Locale.ROOT, "[%d,%.1f,%.1f,%.2f,%.2f,%.2f]", o.hits, o.damage, o.getHealth(), o.getX(), o.getY(), o.getZ())).toList());
        if (walker != null && walkers.isEmpty()) each = String.format(Locale.ROOT, "[0,0,%.1f,%.2f,%.2f,%.2f]", walker.getHealth(), w.x, w.y, w.z);
        return said + "," + (t instanceof Walker o ? walkers.indexOf(o) : t != null && t == walker ? 0 : -1) + ",[" + each + "]," + String.format(Locale.ROOT, "%.1f", m.getHealth()) + (i == 0 ? "," + pose(m) : "") + "]";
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
