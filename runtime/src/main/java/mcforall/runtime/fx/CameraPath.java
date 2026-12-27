package mcforall.runtime.fx;

import net.minecraft.util.Mth;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/** Where the camera of a {@link Part.Camera} is. The client asks for every frame, and the bridge to Bedrock for as often as it needs. */
public final class CameraPath {
    private static final double SKIN = 0.25;             // blocks between the camera and a wall

    /** A place and a way to look, in degrees. {@code far}: blocks to what it looks at; 0 is a player's own eyes, that look at nothing special. */
    public record Pose(Vec3 at, float yaw, float pitch, double far) {
        public Pose(Vec3 at, float yaw, float pitch) {
            this(at, yaw, pitch, 0);
        }

        public static Pose toward(Vec3 at, Vec3 look) {
            Vec3 d = look.subtract(at);
            return new Pose(at, (float) Math.toDegrees(Math.atan2(-d.x, d.z)), (float) Math.toDegrees(-Math.atan2(d.y, d.horizontalDistance())), d.length());
        }

        private Pose seen(Pose other) {
            return far > 0 || other.far == 0 ? this : new Pose(at, yaw, pitch, at.distanceTo(other.ahead(other.far)));
        }

        /** Between two poses that look at the same it goes around that, so that it stays in view; between two that stand in the same place it only turns. */
        public Pose to(Pose other, float u) {
            Pose a = seen(other), b = other.seen(this);
            Vec3 look = a.ahead(a.far), next = b.ahead(b.far), straight = at.lerp(other.at, u);
            float y = yaw + Mth.wrapDegrees(other.yaw - yaw) * u, p = pitch + (other.pitch - pitch) * u;
            double moved = at.distanceTo(other.at), turned = look.distanceTo(next), around = moved < 1e-6 ? 0 : moved / (moved + turned);
            double f = Mth.lerp((double) u, a.far, b.far);
            Vec3 bent = look.lerp(next, u).subtract(Vec3.directionFromRotation(p, y).scale(f));
            return new Pose(straight.lerp(bent, around), y, p, f);
        }

        /** Whether the way to another is no straight line, for Bedrock, which knows only those. */
        public boolean bends(Pose other) {
            return to(other, 0.5f).at.distanceTo(at.lerp(other.at, 0.5)) > 0.3;
        }

        /** A point in front of it. */
        public Vec3 ahead(double far) {
            return at.add(Vec3.directionFromRotation(pitch, yaw).scale(far));
        }
    }

    private static final int SILENT = 10, LOST = 600;     // client ticks without a word of the server: it hangs; it is gone
    private static final double STEP = 1.5, BEHIND = 10;  // ticks that the two may differ; so many ahead the picture stands still

    private CameraPath() {}

    /** How fast the time on a screen goes when it is so many ticks ahead of the server, which said something so many ticks ago. */
    public static float pace(double ahead, int quiet) {
        if (quiet > LOST) return 1;
        if (quiet > SILENT) return 0;
        return Math.abs(ahead) < STEP ? 1 : (float) Math.clamp(1 - ahead / BEHIND, 0, 2);
    }

    /**
     * At {@code t} seconds, or null when it is over. {@code origin}, {@code yaw}: what the shots are measured from. {@code from}: where the camera was.
     * {@code eyes}: where it goes back to.
     */
    public static Pose at(Part.Camera c, float t, Vec3 origin, float yaw, float scale, Pose from, Pose eyes, Level level, Entity viewer) {
        Pose last = from;
        for (Part.Shot s : c.shots()) {
            Pose next = null;
            if (t < s.seconds() + s.hold()) {
                next = pose(s, origin, yaw, scale, level, viewer);
                return t >= s.seconds() ? next : last.to(next, ease(s.ease(), t / s.seconds()));
            }
            t -= s.seconds() + s.hold();
            last = pose(s, origin, yaw, scale, null, viewer);
        }
        if (t >= c.back()) return null;
        return clear(last, origin, level, viewer).to(eyes, ease("in_out_sine", t / c.back()));
    }

    /** The place of one shot. {@code level}: null for without looking whether something is in the way. */
    public static Pose pose(Part.Shot s, Vec3 origin, float yaw, float scale, Level level, Entity viewer) {
        Vec3 look = point(s.look(), origin, yaw, scale);
        return clear(Pose.toward(point(s.at(), origin, yaw, scale), look), look, level, viewer);
    }

    static Vec3 point(double[] p, Vec3 origin, float yaw, float scale) {
        Vec3 ahead = Vec3.directionFromRotation(0, yaw), right = new Vec3(-ahead.z, 0, ahead.x);
        return origin.add(ahead.scale(p[0] * scale)).add(0, p[1] * scale, 0).add(right.scale(p[2] * scale));
    }

    /** In front of whatever stands between it and what it looks at. */
    private static Pose clear(Pose p, Vec3 look, Level level, Entity viewer) {
        if (level == null || viewer == null) return p;
        HitResult hit = level.clip(new ClipContext(look, p.at(), ClipContext.Block.VISUAL, ClipContext.Fluid.NONE, viewer));
        double far = hit.getLocation().distanceTo(look);
        if (hit.getType() == HitResult.Type.MISS || far < 1) return p;          // what it looks at may lie in the ground
        return new Pose(look.add(p.at().subtract(look).normalize().scale(far - SKIN)), p.yaw(), p.pitch(), far - SKIN);
    }

    /** The same as {@code eased} in mcforall/fx/parts.py, and as Bedrock. */
    public static float ease(String name, float u) {
        if (u <= 0 || u >= 1) return Math.clamp(u, 0f, 1f);
        if (name.equals("linear")) return u;
        if (name.equals("spring")) return (float) ((Math.sin(u * Math.PI * (0.2 + 2.5 * u * u * u)) * Math.pow(1 - u, 2.2) + u) * (1 + 1.2 * (1 - u)));
        String curve = name.substring(name.lastIndexOf('_') + 1);
        if (name.startsWith("in_out_")) return (float) (u < 0.5 ? begin(curve, 2 * u) / 2 : 1 - begin(curve, 2 - 2 * u) / 2);
        return (float) (name.startsWith("out_") ? 1 - begin(curve, 1 - u) : begin(curve, u));
    }

    private static double begin(String curve, double u) {
        return switch (curve) {
            case "sine" -> 1 - Math.cos(u * Math.PI / 2);
            case "quad" -> u * u;
            case "cubic" -> u * u * u;
            case "quart" -> Math.pow(u, 4);
            case "quint" -> Math.pow(u, 5);
            case "expo" -> u <= 0 ? 0 : Math.pow(2, 10 * u - 10);
            case "circ" -> 1 - Math.sqrt(Math.max(0, 1 - u * u));
            case "back" -> 2.70158 * u * u * u - 1.70158 * u * u;
            case "elastic" -> u <= 0 || u >= 1 ? u : -Math.pow(2, 10 * u - 10) * Math.sin((u * 10 - 10.75) * 2 * Math.PI / 3);
            case "bounce" -> {
                double v = 1 - u;
                double middle = v < 1 / 2.75 ? 0 : v < 2 / 2.75 ? 1.5 / 2.75 : v < 2.5 / 2.75 ? 2.25 / 2.75 : 2.625 / 2.75;
                double low = v < 1 / 2.75 ? 0 : v < 2 / 2.75 ? 0.75 : v < 2.5 / 2.75 ? 0.9375 : 0.984375;
                yield 1 - (7.5625 * (v - middle) * (v - middle) + low);
            }
            default -> u;
        };
    }
}
