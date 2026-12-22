package mcforall.runtime.fx;

import mcforall.runtime.CarriedMob;
import net.minecraft.network.protocol.game.ClientboundSetEntityMotionPacket;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Vector3d;

import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import java.util.function.Supplier;

/**
 * Moves whatever is near: away from a place, towards it, around it, or along with it. The server does it, for players on Java and on Bedrock alike. It gives something speed
 * in one direction and never more than was asked, so it does not matter how long it goes on or how many of them there are.
 */
final class Forces {
    private static final double QUICK = 0.2;             // share of its speed that it gives in one tick
    private static final double NEAR = 0.8;              // blocks from the middle in which what comes there slows down

    private static final double FALLS = 1.6;             // blocks per second that everything falls faster in a tick: lifting takes at least that

    /** In which tick a player last got something. Their own game moves them and tells a moment later how fast, so what comes in the same tick goes on from what they got. */
    private static final Map<Entity, Integer> GOT = new WeakHashMap<>();

    private Forces() {}

    static void blow(ServerLevel level, Part.Force f, Supplier<Stage.Spot> where, float scale, Entity source, float left) {
        Stage.Spot spot = where.get();
        if (spot == null) return;
        double radius = f.radius() * scale, most = f.seconds() == 0 ? 1 : QUICK;
        int now = level.getServer().getTickCount();
        for (Entity e : level.getEntities(source, AABB.ofSize(spot.at(), radius * 2, radius * 2, radius * 2))) {
            if (!takes(f.what(), e) || source != null && (e.isPassengerOfSameVehicle(source) || source.hasIndirectPassenger(e))) continue;
            boolean fresh = e instanceof ServerPlayer && !Integer.valueOf(now).equals(GOT.get(e));
            Vec3 v = fresh ? e.getKnownMovement() : e.getDeltaMovement();
            Vec3 went = e instanceof ServerPlayer ? v : new Vec3(e.getX() - e.xo, v.y, e.getZ() - e.zo);
            Vec3 more = more(f, spot, e.getBoundingBox().getCenter(), v.scale(20), went.scale(20), radius, most).scale(0.05);
            if (more.lengthSqr() < 1e-6) continue;
            if (fresh) e.setDeltaMovement(v);
            e.push(more.x, more.y, more.z);
            if (more.y > 0) e.resetFallDistance();
            if (e instanceof ServerPlayer p) {               // at once: until the next tick the server slows down what it thinks that they do
                GOT.put(p, now);
                p.connection.send(new ClientboundSetEntityMotionPacket(p));
            } else {
                e.hurtMarked = true;
            }
        }
        if (f.what().contains("bodies")) {
            for (Rubble r : Bodies.pieces(level)) {
                RigidBody b = r.body();
                Vec3 v = new Vec3(b.velocity.x, b.velocity.y, b.velocity.z), more = more(f, spot, new Vec3(b.at.x, b.at.y, b.at.z), v, v, radius, most);
                if (more.lengthSqr() > 1e-3) b.push(new Vector3d(more.x, more.y, more.z), new Vector3d(0, b.hy * 0.3, 0));
            }
        }
        if (left > 0.05f) Effects.later(level, 0.05f, () -> blow(level, f, where, scale, source, left - 0.05f));
    }

    /** A blast throws the pieces that lie around as well. */
    static void scatter(ServerLevel level, Vec3 at, double radius, double speed) {
        for (Rubble r : Bodies.pieces(level)) {
            RigidBody b = r.body();
            Vector3d way = new Vector3d(b.at).sub(at.x, at.y - 0.5, at.z);
            double far = way.length();
            if (far < radius && far > 1e-3 && b.velocity.length() < speed) b.push(way.mul(speed * (1 - far / radius) / far), new Vector3d(0, -b.hy * 0.5, 0));
        }
    }

    private static boolean takes(List<String> what, Entity e) {
        if (e.isSpectator() || e.noPhysics) return false;
        if (e instanceof Player p) return what.contains("players") && !p.getAbilities().flying;
        if (e instanceof CarriedMob m && (m.body() != null || m.definition().scenery())) return m.body() != null && what.contains("bodies");
        return what.contains(e instanceof LivingEntity ? "creatures" : "items");
    }

    /**
     * What its speed changes, in blocks per second. {@code went}: how fast it really moved, before the ground slowed it down to {@code v}: that is made good, or on the ground
     * it would never come near the speed that was asked. {@code most}: the share of the speed of this force that may come in one time.
     */
    static Vec3 more(Part.Force f, Stage.Spot spot, Vec3 at, Vec3 v, Vec3 went, double radius, double most) {
        Vec3 out = at.subtract(spot.at());
        double far = out.length();
        if (far > radius) return Vec3.ZERO;
        double less = 1 - far / radius * (far / radius);
        Vec3 way = switch (f.way()) {
            case "around" -> new Vec3(out.z, 0, -out.x).normalize();
            case "along" -> spot.way().normalize();
            case "towards" -> far < 1e-3 ? Vec3.ZERO : out.scale(-Math.min(1, far / NEAR) / far);
            default -> far < 1e-3 ? new Vec3(0, 1, 0) : out.scale(1 / far);
        };
        Vec3 more = give(way, f.speed() * less, v, went, most);
        if (f.lift() == 0) return more;
        Vec3 up = give(new Vec3(0, Math.signum(f.lift()), 0), Math.abs(f.lift()) * less, v, v, most);
        return more.add(up).add(0, f.lift() > 0 && most < 1 && up.y > 0 ? FALLS : 0, 0);
    }

    private static Vec3 give(Vec3 way, double speed, Vec3 v, Vec3 went, double most) {
        if (way.lengthSqr() < 1e-9) return Vec3.ZERO;
        Vec3 there = way.normalize();
        double has = v.dot(there), lacks = speed * way.length() - has, lost = Math.max(0, went.dot(there) - Math.max(0, has));
        return lacks <= 0 ? Vec3.ZERO : there.scale(Math.min(lacks, speed * most + lost));
    }
}
