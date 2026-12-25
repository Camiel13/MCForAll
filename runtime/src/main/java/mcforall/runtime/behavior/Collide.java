package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import it.unimi.dsi.fastutil.ints.Int2IntOpenHashMap;
import mcforall.runtime.BodyPart;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.Deed;
import net.minecraft.network.protocol.game.ClientboundSetEntityMotionPacket;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Whoever it runs into, or falls on, gets hurt by how fast the two came together, and is thrown aside. It looks for others only in a tick in which it goes faster than {@code above} itself,
 * so what stands, lies or walks costs one comparison.
 */
public final class Collide implements Behavior {
    private static final double JUMP = 5;                // blocks in one tick: more is a teleport
    private static final double NEAR = 0.05;             // blocks between two that count as touching
    private static final double HARDEST = 2, UP = 0.4;   // blocks per tick that it throws somebody, at most

    private final double above, per, limit, push;
    private final int cooldown;
    private final String who, when;
    private final Set<String> names = new HashSet<>();   // of the hitboxes that count, or none for its whole body
    private final Deed deed;
    private final Int2IntOpenHashMap met = new Int2IntOpenHashMap();         // whom it hit, and until when that one is left alone
    private List<BodyPart> parts;
    private Vec3 last;

    /** A box where it is now, and the way that it came in this tick. */
    private record Mover(AABB box, Vec3 way) {}

    Collide(CarriedMob mob, Behaviors.Params p) {
        above = Behaviors.clampFinite(p.number("above", 6), 6, 1, 100) / 20;
        per = Behaviors.clampFinite(p.number("per", 1), 1, 0, 100);
        limit = Behaviors.clampFinite(p.number("limit", 20), 20, 0, 1000);
        push = Behaviors.clampFinite(p.number("throws", 0.6), 0.6, 0, 5);
        cooldown = (int) Math.round(Behaviors.clampFinite(p.number("again", 1), 1, 0, 60) * 20);
        who = p.text("who", "all");
        when = p.text("when", null);
        for (JsonElement e : p.json().getAsJsonArray("hitboxes")) names.add(e.getAsString());
        deed = Deed.of(p.json());
    }

    @Override
    public void tick(CarriedMob mob) {
        if (mob.level() instanceof ServerLevel level) follow(mob, level);
    }

    /** It is about to be gone, {@code ahead} further: what it runs into on that last bit. */
    void last(CarriedMob mob, ServerLevel level, Vec3 ahead) {
        follow(mob, level);
        if (ahead.length() >= above && ahead.length() < JUMP && names.isEmpty() && mob.holds(when)) meet(mob, level, List.of(new Mover(box(mob).move(ahead), ahead)), ahead);
    }

    /** The way that it went since the last time. */
    private void follow(CarriedMob mob, ServerLevel level) {
        Vec3 now = mob.position(), before = last;
        last = now;
        if (before == null || mob.isRemoved() || mob.isDeadOrDying()) return;
        Body body = mob.body();
        double least = above * above;
        if (names.isEmpty()) {
            boolean hangs = body != null && body.hangs();
            if (hangs ? body.fastest() < above : now.distanceToSqr(before) < least) return;
            Vec3 way = level(mob.onGround(), now.subtract(before));
            if (!hangs && way.lengthSqr() < least || way.lengthSqr() > JUMP * JUMP || !mob.holds(when)) return;
            meet(mob, level, List.of(new Mover(box(mob), way)), Vec3.ZERO);
            return;
        }
        if (parts == null) parts = mob.parts().stream().filter(p -> names.contains(p.name)).toList();
        double step = mob.onGround() ? Math.max(0, now.y - before.y) : 0;
        List<Mover> fast = null;
        for (BodyPart p : parts) {
            Vec3 leaned = p.tipped();
            double x = p.getX() - p.xo - leaned.x, y = p.getY() - p.yo - step - leaned.y, z = p.getZ() - p.zo - leaned.z, far = x * x + y * y + z * z;
            if (far < least || far > JUMP * JUMP) continue;
            if (fast == null) fast = new ArrayList<>();
            fast.add(new Mover(p.getBoundingBox(), new Vec3(x, y, z)));
        }
        if (fast != null && mob.holds(when)) meet(mob, level, fast, Vec3.ZERO);
    }

    /** All that it can touch the way it lies now. */
    private static AABB box(CarriedMob mob) {
        Body body = mob.body();
        return body == null ? mob.getBoundingBox() : body.around();
    }

    /** Going up a step takes one tick, and is no speed. */
    private static Vec3 level(boolean ground, Vec3 way) {
        return ground && way.y > 0 ? new Vec3(way.x, 0, way.z) : way;
    }

    /** {@code ahead}: how far from where it is now the boxes are. */
    private void meet(CarriedMob mob, ServerLevel level, List<Mover> movers, Vec3 ahead) {
        AABB area = null;
        for (Mover m : movers) {
            AABB one = m.box.minmax(m.box.move(m.way.scale(-1)));
            area = area == null ? one : area.minmax(one);
        }
        met.values().removeIf(until -> until <= mob.tickCount);
        Body body = mob.body();
        for (LivingEntity e : level.getEntitiesOfClass(LivingEntity.class, area.inflate(1), e -> may(mob, body, e))) {
            Vec3 went = went(e), hit = null, how = null;
            for (Mover m : movers) {
                Vec3 way = body != null && body.hangs() ? body.speedAt(e.getBoundingBox()) : m.way, both = way.subtract(went);
                if (way.lengthSqr() < above * above || both.lengthSqr() <= above * above || how != null && both.lengthSqr() <= how.lengthSqr()) continue;
                Vec3 at = meets(m.box, both, e.getBoundingBox());
                if (at == null || body != null && !body.sweeps(e.getBoundingBox(), both, ahead) || !names.isEmpty() && !clear(mob, m, e)) continue;
                hit = at;
                how = both;
            }
            if (how == null) continue;
            blow(mob, level, e, hit, how);
            if (mob.isRemoved()) return;
        }
    }

    private boolean may(CarriedMob mob, Body body, LivingEntity e) {
        if (e == mob || !e.isAlive() || e.isSpectator() || met.containsKey(e.getId()) || e.isPassengerOfSameVehicle(mob)) return false;
        if (who.equals("players") && !(e instanceof Player) || who.equals("creatures") && e instanceof Player) return false;
        if (e instanceof CarriedMob m && (m.body() != null || m.definition().scenery())) return false;
        if (body == null) return !Deed.spares(mob, e);
        return !body.leaves(e) && (body.thrower() == null || !Deed.spares(body.thrower(), e));
    }

    /** How far somebody went in this tick. What a player does is known from their own game. */
    private static Vec3 went(LivingEntity e) {
        Vec3 v = level(e.onGround(), e instanceof Player ? e.getKnownMovement() : new Vec3(e.getX() - e.xo, e.getY() - e.yo, e.getZ() - e.zo));
        return Behaviors.finite(v) && v.lengthSqr() < JUMP * JUMP ? v : Vec3.ZERO;
    }

    /** A bone can stick through a wall. */
    private static boolean clear(CarriedMob mob, Mover m, LivingEntity e) {
        return Attack.clear(mob, m.box.getCenter(), e.getBoundingBox().getCenter());
    }

    /**
     * Where the middle of {@code box} was when it came against {@code other}, or null when they missed each other. {@code both}: how it moved in this tick as seen from the other, so nothing goes
     * through somebody, however fast. When they were in each other all the time it counts only if it goes further in.
     */
    static Vec3 meets(AABB box, Vec3 both, AABB other) {
        Vec3 end = box.getCenter(), start = end.subtract(both);
        AABB room = other.inflate(box.getXsize() / 2 + NEAR, box.getYsize() / 2 + NEAR, box.getZsize() / 2 + NEAR);
        if (room.contains(start)) return both.dot(other.getCenter().subtract(start)) > 0 ? start : null;
        return room.clip(start, end).orElse(null);
    }

    /** What a blow takes, at a speed in blocks per second. */
    static double damage(double speed, double above, double per, double limit) {
        return Math.min(limit, Math.max(0, speed - above) * per);
    }

    private void blow(CarriedMob mob, ServerLevel level, LivingEntity e, Vec3 at, Vec3 how) {
        double speed = how.length() * 20, amount = damage(speed, above * 20, per, limit);
        met.put(e.getId(), mob.tickCount + cooldown);
        Body body = mob.body();
        LivingEntity by = body != null && body.thrower() != null ? body.thrower() : mob;
        Vec3 before = e.onGround() ? e.getDeltaMovement().multiply(1, 0, 1) : e.getDeltaMovement();
        if (amount > 0 && !e.hurtServer(level, level.damageSources().mobAttack(by), (float) amount)) return;       // a shield, or somebody whom nothing hurts
        e.setDeltaMovement(before);                    // the game pushes away from where it is now, and what is fast may be past them already
        double share = body == null ? 1 : body.share(), hard = Math.min(HARDEST, how.length() * push * share * (1 - e.getAttributeValue(Attributes.KNOCKBACK_RESISTANCE)));
        if (hard > 0 && !(e instanceof Player p && p.getAbilities().flying)) {
            Vec3 way = how.multiply(1, 0, 1);
            if (way.lengthSqr() < 1e-3) way = e.position().subtract(at).multiply(1, 0, 1);         // it fell on them
            way = way.normalize();
            e.push(way.x * hard, Math.min(UP, 0.1 + hard * 0.25), way.z * hard);
        }
        if (e instanceof ServerPlayer p) {             // at once, and not again: until the end of the tick the server slows down what it thinks that they do
            p.connection.send(new ClientboundSetEntityMotionPacket(p));
            p.hurtMarked = false;
        } else {
            e.hurtMarked = true;
        }
        if (body != null) body.slow(share);
        AABB b = e.getBoundingBox();
        Vec3 spot = new Vec3(Math.clamp(at.x, b.minX, b.maxX), Math.clamp(at.y, b.minY, b.maxY), Math.clamp(at.z, b.minZ, b.maxZ));
        Deed.Aim aim = new Deed.Aim(spot, how.normalize().scale(-1), e);
        deed.run(by, level, aim, aim, null);
        mob.hit(speed);
    }
}
