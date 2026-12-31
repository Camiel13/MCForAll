package mcforall.runtime.fx;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/**
 * The camera of a player whom a creature holds: their own eyes are between its claws and under its belly, and see nothing but the inside of it. So it goes back, far enough to have both of them in view, all
 * around with the mouse, and comes home when it lets go. The way of looking stays theirs all the time, so nothing turns. The client asks for every frame, and the bridge to Bedrock for as often as it needs.
 */
public final class Grip {
    /** How much of a way is free, from 0 to 1. */
    public interface Room {
        double free(Vec3 from, Vec3 to);
    }

    public static final double INTO = 0.6, BACK = 0.5;   // seconds
    private static final double HEAD = 1, SKIN = 0.3;    // blocks from the eyes, or it would be in their own head; and before a wall

    private final double since;
    private double loose = -1, last, room = 1;
    private Vec3 away = Vec3.ZERO;                       // from the eyes to where the camera was while it still held them

    public Grip(double now) {
        since = last = now;
    }

    /** Whom this one hangs in the claws of, and is to see that from outside; or null. */
    public static CarriedMob of(Player player) {
        return player.getVehicle() instanceof CarriedMob m && m.sight() > 0 && m.held() == player ? m : null;
    }

    public static Room room(Entity viewer) {
        return (from, to) -> {
            HitResult hit = viewer.level().clip(new ClipContext(from, to, ClipContext.Block.VISUAL, ClipContext.Fluid.NONE, viewer));
            double all = from.distanceTo(to);
            return hit.getType() == HitResult.Type.MISS || all < 1e-6 ? 1 : Math.max(0, hit.getLocation().distanceTo(from) - SKIN) / all;
        };
    }

    /** It let go. */
    public void loose(double now) {
        if (loose < 0) loose = now;
    }

    /** Whether it let go already, and this only comes home. */
    public boolean gone() {
        return loose >= 0;
    }

    public boolean over(double now) {
        return loose >= 0 && (now - loose >= BACK || away.length() * left(now) < HEAD);
    }

    private double left(double now) {
        return 1 - CameraPath.ease("in_out_sine", (float) ((now - loose) / BACK));
    }

    /** {@code middle}: that of the creature. It stays {@code far} blocks from halfway between that and the eyes. */
    public CameraPath.Pose at(double now, Vec3 eyes, float yaw, float pitch, Vec3 middle, double far, Room free) {
        Vec3 look = Vec3.directionFromRotation(pitch, yaw), off;
        if (loose < 0) {
            Vec3 there = eyes.lerp(middle, 0.5).subtract(look.scale(far)).subtract(eyes);
            // Before a wall at once, and back again bit by bit: it does not jump each time that a pillar goes by
            room = Math.min(free.free(eyes, eyes.add(there)), room + Math.max(0, now - last));
            off = away = there.scale(room * CameraPath.ease("in_out_sine", (float) ((now - since) / INTO)));
        } else {
            off = away.scale(left(now));
            off = off.scale(free.free(eyes, eyes.add(off)));
        }
        last = now;
        return new CameraPath.Pose(eyes.add(off.length() < HEAD ? look.scale(-HEAD) : off), yaw, pitch);
    }
}
