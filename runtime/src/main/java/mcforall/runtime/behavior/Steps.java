package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.control.MoveControl;
import net.minecraft.world.phys.Vec3;

/**
 * How it puts its feet. The game turns whatever walks up to 90 degrees in one tick, at full speed; here it turns as fast as something of its size can, and goes slower for as long as it
 * looks another way, so that it does not run circles around the place where it wants to be. It can also step aside while it keeps looking at somebody.
 */
//? if >=26.2
public final class Steps extends MoveControl<CarriedMob> {
//? else
//~ public final class Steps extends MoveControl {
//? end
    private static final double TURNING = 0.5;             // of its speed, what is left while what flies or swims turns to where it goes

    private final CarriedMob self;
    private float ahead, aside, yaw;
    private double pace;
    private int left;

    public Steps(CarriedMob mob) {
        super(mob);
        self = mob;
    }

    /** Step this much ahead and to its left, both -1 to 1, and turn to {@code yaw}. Has to be said again every few ticks. */
    void step(double ahead, double aside, double speed, float yaw) {
        this.ahead = (float) ahead;
        this.aside = (float) aside;
        this.yaw = yaw;
        pace = asked(speed);
        left = 3;
        operation = Operation.WAIT;
    }

    @Override
    public void setWantedPosition(double x, double y, double z, double speed) {
        super.setWantedPosition(x, y, z, asked(speed));
    }

    /** What the game has to be told to go so many times as fast: it multiplies by it twice, once as speed and once as how hard it pushes, so twice as much would go four times as fast. */
    public static double asked(double times) {
        return Math.sqrt(Math.max(0, times));
    }

    /** No longer aside. */
    void still() {
        if (left > 0) self.setXxa(0);
        left = 0;
    }

    /** How something leaves one place, in blocks per tick, to come down at another after going {@code high} blocks above both. The numbers are those with which the game lets a body fly. */
    public static Vec3 toss(Vec3 from, Vec3 to, double high, double gravity) {
        Vec3 way = to.subtract(from);
        double flat = way.horizontalDistance(), top = Math.max(0, way.y) + Math.max(0.3, high);
        double[] v = {0, 0};
        for (int ticks = 6; ticks <= 160; ticks++) {
            v = Cast.speeds(flat, way.y, ticks, gravity);
            double y = 0, up = v[1];
            for (; up > 0; up = (up - gravity) * 0.98) y += up;
            if (y >= top && v[0] < 3.5) break;
        }
        return flat < 1e-3 ? new Vec3(0, v[1], 0) : new Vec3(way.x / flat * v[0], v[1], way.z / flat * v[0]);
    }

    /**
     * Degrees to turn in this tick when it still has {@code off} to go and turned {@code before} in the last one. {@code quick}: how much faster it can turn than a tick ago. It begins to
     * slow down in time to be still when it is there.
     */
    public static float turn(float off, float before, float most, float quick) {
        float far = Math.abs(off);
        if (far < 0.5f && Math.abs(before) <= Math.max(0.5f, quick * 2)) return off;      // it is there: it does not swing past it
        if (far > 120 && before * off < 0) off = Math.copySign(180, before);
        float want = Math.copySign(Math.min(most, quick * ((float) Math.sqrt(0.25f + 2 * Math.abs(off) / quick) - 0.5f)), off);
        float now = Mth.approach(before, want, Math.abs(want) < Math.abs(before) ? quick * 1.5f : quick);
        return now * off > 0 && Math.abs(now) > Math.abs(off) ? off : now;
    }

    /**
     * Degrees that a body goes along in this tick with what the game makes of it, {@code off} from where it is. It follows what turns evenly to the letter, and catches up without a jerk
     * with what jumps: the body of somebody who stands goes after the head in bits. The rest is for the next tick.
     */
    public static float follow(float off, float before, float most, float quick) {
        return Math.abs(off) <= most && Math.abs(off - before) <= quick ? off : turn(off, before, most, quick);
    }

    /** The same speed without what goes backwards for who looks that way: nothing dives tail first. */
    public static Vec3 noseFirst(Vec3 v, float yaw) {
        Vec3 nose = Vec3.directionFromRotation(0, yaw);
        return v.subtract(nose.scale(Math.min(0, v.x * nose.x + v.z * nose.z)));
    }

    /** How much faster something can turn than a tick ago when it turns {@code most} degrees in a tick at most, and needs so many {@code ticks} to get up to speed on foot. */
    public static float quick(float most, float ticks) {
        float light = Math.max(1.5f, most * 0.45f);
        return ticks < 1.2f ? light : Math.min(light, most / (ticks * 0.6f));
    }

    /**
     * What the feet of something heavy add to its speed in this tick. {@code last}: what they added before. {@code input, speed, yaw}: as the game has them. {@code usual}: its walking speed.
     * {@code ticks}: so many until it is at that speed; it halts in less.
     */
    public static Vec3 push(Vec3 last, Vec3 input, float speed, float yaw, double usual, double ticks) {
        Vec3 in = input.lengthSqr() < 1e-7 ? Vec3.ZERO : (input.lengthSqr() > 1 ? input.normalize() : input).scale(speed);
        double r = Math.toRadians(yaw), s = Math.sin(r), c = Math.cos(r);
        Vec3 want = new Vec3(in.x * c - in.z * s, in.y, in.z * c + in.x * s), more = want.subtract(last);
        double most = Math.max(usual * usual, Math.max(want.length(), last.length())) / (want.lengthSqr() < last.lengthSqr() ? ticks * 0.6 : ticks), far = more.length();
        return far <= most || far < 1e-6 ? want : last.add(more.scale(most / far));
    }

    @Override
    public void tick() {
        if (self.flight() != null && self.flight().airborne() || self.swimming()) {       // a way over land that it was still on would turn it away from where it goes now
            operation = Operation.WAIT;
            left = 0;
            return;
        }
        if (left > 0) {
            float speed = (float) (pace * self.getAttributeValue(Attributes.MOVEMENT_SPEED));
            self.setYRot(self.steer(self.getYRot(), yaw, self.turning()));
            if (ahead > 0 && aside == 0) speed *= along(Mth.wrapDegrees(yaw - self.getYRot()));
            self.setSpeed(speed);
            self.setZza(ahead * speed);
            self.setXxa(aside * speed);
            if (--left == 0) {
                self.setZza(0);
                self.setXxa(0);
            }
            return;
        }
        boolean goes = operation == Operation.MOVE_TO;
        super.tick();
        if (!goes) return;
        double x = wantedX - self.getX(), z = wantedZ - self.getZ();
        if (x * x + z * z < 0.01) return;
        float off = Math.abs(Mth.wrapDegrees((float) Math.toDegrees(Math.atan2(-x, z)) - self.getYRot()));
        self.setSpeed(self.getSpeed() * along(off));
    }

    /** The part of its speed that it keeps while it has so many degrees to turn. */
    private static float along(float off) {
        return Math.clamp(1.2f - Math.abs(off) / 75f, 0.12f, 1f);
    }

    @Override
    protected float rotlerp(float from, float to, float most) {
        return Mth.wrapDegrees(self.steer(from, to, Math.min(most, self.turning())));
    }

    /** What is left of its speed a tick later, for what came out of a dive faster than it flies: that runs out in half a second, for it does not brake in one tick. */
    static double runsOut(double fast, double most) {
        return fast <= most ? fast : most + (fast - most) * 0.82;
    }

    /** The highest ground under a body that is there. */
    interface Floor {
        double under(double x, double z);
    }

    private static final int OVER = 7;                     // ticks before an edge in which what flies begins to go over it

    /**
     * What flies has no step to take: an edge on its way would stop it dead, or lift it in one tick. So it is that high in time. What is higher than {@code most} is a wall, for something else
     * to go around. {@code far}: blocks that it still goes that way.
     */
    static Vec3 over(Vec3 at, Vec3 v, double far, double most, Floor floor) {
        double fast = v.horizontalDistance(), up = v.y;
        if (fast < 1e-3) return v;
        double last = floor.under(at.x, at.z);
        for (int i = 1; i <= OVER && fast * (i - 1) <= far; i++) {
            double top = floor.under(at.x + v.x * i, at.z + v.z * i), need = Math.min((top + 0.05 - at.y) / i, 0.4 + fast * 0.5);        // no jump of its own
            if (top > at.y + most) break;
            if (top > last && need > v.y) up = Math.max(up, v.y + (need - v.y) * Math.min(1, 2.5 / i));          // the closer, the more of it
            last = top;
        }
        return up == v.y ? v : new Vec3(v.x, up, v.z);
    }

    /** A way that turns towards another one, no more than so many degrees. Both are 1 long. */
    static Vec3 bend(Vec3 way, Vec3 to, double degrees) {
        double off = Math.acos(Math.clamp(way.dot(to), -1, 1)), most = Math.toRadians(degrees);
        if (off <= most) return to;
        if (Math.PI - off < 1e-3) to = to.add(0, 0.01, 0).normalize();        // right behind it, so any side is as good
        off = Math.acos(Math.clamp(way.dot(to), -1, 1));
        double sin = Math.sin(off);
        return sin < 1e-6 ? way : way.scale(Math.sin(off - most) / sin).add(to.scale(Math.sin(most) / sin)).normalize();
    }

    /**
     * The next speed of something that flies or swims. It goes where its nose points: when it has to go another way it turns, slower while it still looks elsewhere, and does not slide there sideways or backwards.
     * quick: how much of the way to that speed it gets in one tick. slide: how much it loses in one tick of what goes another way than its nose. most: blocks per tick that it may go sideways or
     * backwards all the same, such as while it aims; 0 is none. gain: how much faster or slower it gets in one tick at most.
     */
    static Vec3 along(float yaw, Vec3 v, Vec3 want, double quick, double slide, double most, double gain) {
        double r = Math.toRadians(yaw), x = -Math.sin(r), z = Math.cos(r);
        double ahead = want.x * x + want.z * z, aside = want.x * z - want.z * x, a = v.x * x + v.z * z, b = v.x * z - v.z * x;
        if (most > 0) {
            ahead = Math.max(ahead, -most);
            aside = Math.clamp(aside, -most, most);
        } else {
            ahead = Math.max(ahead, want.horizontalDistance() * TURNING);
            aside = 0;
        }
        a += Math.clamp((ahead - a) * (a < 0 && ahead > a ? Math.max(quick, slide) : quick), -gain, gain);
        b += (aside - b) * slide;
        return new Vec3(x * a + z * b, v.y + (want.y - v.y) * quick, z * a - x * b);
    }
}
