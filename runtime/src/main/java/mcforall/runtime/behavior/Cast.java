package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.Deed;
import mcforall.runtime.rig.Rig;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * An attack that a project puts together itself: at the marks of its clip it does what its steps say (see {@link Deed}), once, or from one mark until another. A step is for
 * its enemy, for itself, or for the spot where its enemy stood when the clip began, which gives them a chance to get away.
 */
final class Cast extends Attack {
    private static final double MOST = 4, FASTEST = 2.4;   // blocks per tick that a leap may go at, and a stoop through the air

    /** {@code every}: ticks between two times, or 0 for once. {@code leap}: it is at that place at the mark {@code until}. {@code dash}: blocks per tick. {@code climb}: blocks up. */
    private record Step(List<String> marks, String until, int every, String to, String from, boolean leap, double dash, double climb, String flag, String fly, boolean holds, Deed deed,
                        double ahead, double aside, boolean line, boolean cover) {
        boolean moved() {
            return ahead != 0 || aside != 0;
        }
    }

    /** A step that goes on. {@code way}: where a dash goes. */
    private static final class Going {
        private final Set<LivingEntity> done = new HashSet<>();
        private Vec3 way = Vec3.ZERO;
        private int age, lasts;                            // lasts: ticks until the mark that ends it
        private double top;                                // how high a climb goes
        private double fast = -1;                          // blocks per tick of a dash so far
    }

    private final double near, far;
    private final List<Step> steps = new ArrayList<>();
    private final Going[] going;
    private final boolean warns;                       // some of it is shown at its own feet
    private boolean held;
    private final boolean aims;                        // some of it is for its enemy, or goes there
    private Vec3 spot;

    Cast(CarriedMob mob, Behaviors.Params p) {
        super(mob, p);
        JsonArray range = p.json().getAsJsonArray("range");
        near = Behaviors.clampFinite(range.get(0).getAsDouble(), 0, 0, 128);
        far = Behaviors.clampFinite(range.get(1).getAsDouble(), 16, 0, 128);
        for (JsonElement e : p.json().getAsJsonArray("steps")) {
            JsonObject o = e.getAsJsonObject();
            List<String> marks = new ArrayList<>();
            for (JsonElement m : o.getAsJsonArray("marks")) marks.add(m.getAsString());
            steps.add(new Step(marks, Deed.text(o, "until"), (int) Math.round(Deed.number(o, "every") * 20), Deed.text(o, "to"), Deed.text(o, "from"), o.get("leap").getAsBoolean(),
                    Deed.number(o, "dash") / 20, o.has("climb") ? Deed.number(o, "climb") : 0, Deed.text(o, "flag"), Deed.text(o, "fly"),
                    "self".equals(Deed.text(o, "to")) && Deed.text(o, "effect") != null && "feet".equals(Deed.text(o, "at")), Deed.of(o),
                    o.has("ahead") ? Deed.number(o, "ahead") : 0, o.has("aside") ? Deed.number(o, "aside") : 0, o.has("line"), o.has("cover")));
        }
        going = new Going[steps.size()];
        warns = steps.stream().anyMatch(Step::holds);
        aims = steps.stream().anyMatch(s -> !s.to().equals("self") || s.dash() != 0 || s.from() != null) || at != null;
    }

    @Override
    public double near() {
        return near;
    }

    @Override
    public double far() {
        return far;
    }

    @Override
    public boolean ready(CarriedMob mob) {
        return super.ready(mob) && (mob.flight() == null || mob.flight().state() != Flight.State.LANDING);
    }

    @Override
    boolean turnsAlong() {
        return aims;
    }

    @Override
    boolean holds() {
        return held;
    }

    @Override
    boolean warns() {
        return warns;
    }

    @Override
    boolean drives(CarriedMob mob) {
        for (int i = 0; i < going.length; i++) if (going[i] != null && (steps.get(i).leap() || steps.get(i).dash() != 0 || steps.get(i).climb() != 0)) return true;
        return false;
    }

    @Override
    public void start(CarriedMob mob) {
        super.start(mob);
        held = false;
        spot = ground(mob);
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip c, String name) {
        if (clip == null || !clip.equals(c.name()) || mob.isDeadOrDying() || mob.isRemoved() || !(mob.level() instanceof ServerLevel level)) return;
        for (int i = 0; i < going.length; i++) {
            Step s = steps.get(i);
            if (going[i] != null && name.equals(s.until())) end(mob, i, steps.stream().anyMatch(o -> "down".equals(o.fly()) && o.marks().contains(name)));
            if (s.marks().contains(name)) begin(mob, level, c, name, i);
        }
    }

    private void begin(CarriedMob mob, ServerLevel level, Rig.Clip c, String name, int i) {
        Step s = steps.get(i);
        held |= s.holds();
        if (s.flag() != null) mob.setFlag(s.flag().replace("!", ""), !s.flag().startsWith("!"));
        Deed.Aim aim = aim(mob, s), hand = hand(mob, s, aim);
        Going g = s.until() == null ? null : new Going();
        s.deed().run(mob, level, aim, hand, g == null ? null : g.done, reach(s, hand));
        if (s.fly() != null && mob.flight() != null) {
            if (s.fly().equals("up")) mob.flight().up();
            else mob.flight().down();
        }
        going[i] = g;
        if (g == null) return;
        g.way = free(mob) ? hand.way().normalize() : hand.way().multiply(1, 0, 1).normalize();
        g.lasts = Math.max(2, Math.round((c.marks().get(s.until()) - c.marks().get(name)) * 20));
        g.top = mob.getY() + s.climb();
        if (s.leap() && !free(mob)) leap(mob, aim, g.lasts);
        else if (s.dash() != 0) dash(mob, s, g);
    }

    @Override
    public void tick(CarriedMob mob) {
        super.tick(mob);
        boolean on = running(mob) && !mob.isDeadOrDying() && !mob.isRemoved();
        for (int i = 0; i < going.length; i++) {
            Going g = going[i];
            if (g == null) continue;
            if (!on || !(mob.level() instanceof ServerLevel level) || ++g.age > maxRunTicks(mob)) {
                end(mob, i, false);
                continue;
            }
            Step s = steps.get(i);
            if (s.leap()) {
                mob.resetFallDistance();
                if (free(mob)) stoop(mob, aim(mob, s), Math.max(1, g.lasts - g.age), g.age);
            }
            else if (s.dash() != 0) dash(mob, s, g);
            else if (s.climb() != 0 && free(mob)) climb(mob, g);
            if (s.every() > 0 && g.age % s.every() == 0) {
                Deed.Aim aim = aim(mob, s);
                Deed.Aim hand = hand(mob, s, aim);
                s.deed().run(mob, level, aim, hand, null, reach(s, hand));
            } else if (s.every() == 0 && s.deed().radius() > 0 && s.deed().touches()) {        // whoever comes near while it goes on, once each
                Deed.Aim aim = aim(mob, s);
                Deed.Aim hand = hand(mob, s, aim);
                s.deed().touch(mob, level, aim, hand.way(), g.done, reach(s, hand));
            }
        }
        if (!on) {
            spot = null;
            held = false;
        }
    }

    /** {@code lands}: it comes down on the ground now, so it does not sweep up again. */
    private void end(CarriedMob mob, int i, boolean lands) {
        Step s = steps.get(i);
        going[i] = null;
        if (!s.leap() && s.dash() == 0) return;
        if (lands && mob.flight() != null && mob.flight().airborne()) mob.setDeltaMovement(mob.getDeltaMovement().multiply(0.4, 1, 0.4));
        else if (mob.flight() != null && mob.flight().airborne()) mob.flight().sweep(mob.getDeltaMovement());        // on past its enemy and up again
        else if (free(mob)) mob.setDeltaMovement(mob.getDeltaMovement().scale(0.8));
        else {                                             // it runs out, something heavy further than something light
            double left = 1 - mob.nimble() * 0.35;
            mob.setDeltaMovement(mob.getDeltaMovement().multiply(left, 1, left));
            mob.carryOn();
        }
        mob.resetFallDistance();
    }

    /** In the air or in the water, where it goes in every direction. */
    private static boolean free(CarriedMob mob) {
        return mob.flight() != null && mob.flight().airborne() || mob.swimming();
    }

    private static void drive(CarriedMob mob, Vec3 v) {
        if (mob.swimming()) mob.swim().drive(v);
        else mob.flight().drive(v);
    }

    /** Down on its target, or up to it, so that it is there in so many ticks. */
    private static void stoop(CarriedMob mob, Deed.Aim to, int left, int age) {
        Vec3 way = (to.who() == null ? to.at() : to.who().position().add(0, to.who().getBbHeight() * 0.3, 0)).subtract(mob.position());
        double room = to.who() == null ? 0 : (to.who().getBbWidth() + mob.getBbWidth()) * 0.4, far = way.length();
        if (far - room < 0.3) {                            // it is there: on past them, and slower, not dead still in one tick
            drive(mob, mob.getDeltaMovement().multiply(0.75, 0.4, 0.75));
            return;
        }
        Vec3 v = way.scale((far - room) / far / Math.max(1, left - (age < 5 ? 1.5 : 0)));                   // it makes up at once for the ticks in which it gets going
        if (v.length() > FASTEST) v = v.normalize().scale(FASTEST);
        drive(mob, mob.getDeltaMovement().add(v.subtract(mob.getDeltaMovement()).scale(left < 3 ? 0.8 : 0.4)));
    }

    /** Straight up, or down, so that it is that high in time. What it had of speed along the ground runs out. */
    private static void climb(CarriedMob mob, Going g) {
        Vec3 v = mob.getDeltaMovement();
        double up = Math.clamp((g.top - mob.getY()) / Math.max(1, g.lasts - g.age - (g.age < 5 ? 1.5 : 0)), -FASTEST, FASTEST);
        drive(mob, new Vec3(v.x * 0.92, v.y + (up - v.y) * 0.4, v.z * 0.92));
    }

    private static void dash(CarriedMob mob, Step s, Going g) {
        if (free(mob)) {
            drive(mob, g.way.scale(s.dash()));
            return;
        }
        double quick = Math.clamp(mob.nimble(), 0.3, 0.5), lost = Math.min(g.lasts * 0.4, (1 - quick) / quick);          // as far as without the ticks in which it gets going
        if (g.fast < 0) g.fast = Math.clamp(mob.getDeltaMovement().multiply(1, 0, 1).dot(g.way), 0, Math.abs(s.dash())) * Math.signum(s.dash());
        g.fast += (s.dash() * g.lasts / (g.lasts - lost) - g.fast) * quick;
        mob.setDeltaMovement(g.way.x * g.fast, mob.getDeltaMovement().y, g.way.z * g.fast);
    }

    /** Off the ground, so that it comes down at that place after so many ticks. */
    private static void leap(CarriedMob mob, Deed.Aim to, int ticks) {
        Vec3 way = (to.who() == null ? to.at() : to.who().position()).subtract(mob.position());
        double flat = way.horizontalDistance(), room = to.who() == null ? 0 : (to.who().getBbWidth() + mob.getBbWidth()) * 0.4;
        double[] v = speeds(Math.max(0, flat - room), way.y, ticks, mob.getGravity());
        mob.setOnGround(false);
        mob.setDeltaMovement(flat < 1e-3 ? 0 : way.x / flat * v[0], v[1], flat < 1e-3 ? 0 : way.z / flat * v[0]);
        mob.needsSync = true;
    }

    /** How fast it has to leave, along the ground and up, to be so far away and so high after so many ticks. The numbers are those of the game: every tick it moves, falls and is
     * held back by the air. */
    static double[] speeds(double far, double high, int ticks, double gravity) {
        double up = 0, fallen = 0, a = 1, b = 0, along = 0, f = 1;
        for (int i = 0; i < ticks; i++) {
            up += a;
            fallen += b;
            along += f;
            a *= 0.98;
            b = (b - gravity) * 0.98;
            f *= 0.91;
        }
        return new double[]{Math.min(MOST, far / along), Math.min(MOST, (high - fallen) / up)};
    }

    // ---- where it is for ----

    private Vec3 origin(CarriedMob mob, Step s) {
        Vec3 p = s.from() == null ? at == null ? mob.getBoundingBox().getCenter() : mob.locator(at) : mob.locator(s.from());
        return Behaviors.finite(p) ? p : mob.getBoundingBox().getCenter();
    }

    /** Its enemy, when that is still about as near as where the attack may start, or whom its rider looks at. */
    private Deed.Aim aim(CarriedMob mob, Step s) {
        Vec3 from = origin(mob, s);
        if (s.to().equals("spot") && spot == null) spot = ground(mob);
        if (s.moved()) {                                   // so far on and aside, on the ground there; a line stops at the first wall
            Vec3 way = Vec3.directionFromRotation(0, mob.getYRot()), start = s.to().equals("spot") ? spot : mob.position();
            Vec3 at = floor(mob, start.add(way.scale(s.ahead())).add(new Vec3(-way.z, 0, way.x).scale(s.aside())), 2.5);
            return new Deed.Aim(s.line() ? before(mob, from, at.add(0, s.deed().radius(), 0)) : at, new Vec3(0, 1, 0), null);
        }
        if (s.to().equals("self")) return new Deed.Aim(from, mob.getViewVector(1f), mob);
        if (s.to().equals("spot")) return new Deed.Aim(s.line() ? before(mob, from, spot) : spot, new Vec3(0, 1, 0), null);
        LivingEntity t = target(mob);
        Vec3 view = looker(mob).getViewVector(1f);
        Vec3 to = t != null ? t.getBoundingBox().getCenter() : from.add(view.scale(far));
        BlockHitResult wall = mob.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        if (wall.getType() == HitResult.Type.BLOCK) return new Deed.Aim(wall.getLocation(), Vec3.atLowerCornerOf(wall.getDirection().getUnitVec3i()), null);
        return new Deed.Aim(to, t == null ? view : to.subtract(from).normalize(), t);
    }

    private static Deed.Reach reach(Step s, Deed.Aim hand) {
        return s.line() || s.cover() ? new Deed.Reach(s.line() ? hand.at() : null, s.cover()) : null;
    }

    /** That place, or where a block is in the way. */
    private static Vec3 before(CarriedMob mob, Vec3 from, Vec3 to) {
        BlockHitResult wall = mob.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        return wall.getType() == HitResult.Type.BLOCK ? wall.getLocation() : to;
    }

    /** Where things leave from, and the way that goes: to its enemy, or else where it looks. */
    private Deed.Aim hand(CarriedMob mob, Step s, Deed.Aim aim) {
        Vec3 from = origin(mob, s);
        LivingEntity t = target(mob);
        Vec3 way = s.to().equals("self") && !s.moved() ? t == null ? null : t.getBoundingBox().getCenter().subtract(from) : aim.at().subtract(from);
        return new Deed.Aim(from, way == null || way.lengthSqr() < 1e-6 ? looker(mob).getViewVector(1f) : way.normalize(), mob);
    }

    private static LivingEntity looker(CarriedMob mob) {
        return mob.getFirstPassenger() instanceof LivingEntity rider && mob.rideable() ? rider : mob;
    }

    private LivingEntity target(CarriedMob mob) {
        LivingEntity by = looker(mob), t = mob.getTarget();
        if (by != mob) {
            Deed.Aim seen = Deed.look(by, far + 4);
            t = seen == null ? null : seen.who();
        }
        return t != null && t.isAlive() && !t.isRemoved() && t.getBoundingBox().distanceToSqr(mob.getBoundingBox().getCenter()) < (far * 1.5 + 4) * (far * 1.5 + 4) ? t : null;
    }

    /** The ground under its enemy, or a bit ahead. */
    private Vec3 ground(CarriedMob mob) {
        LivingEntity t = target(mob);
        Deed.Aim seen = t == null && looker(mob) != mob ? Deed.look(looker(mob), far) : null;
        Vec3 at = t != null ? t.position() : seen != null ? seen.at() : mob.position().add(mob.getViewVector(1f).multiply(1, 0, 1).normalize().scale(Math.max(near, Math.min(far, 4))));
        return floor(mob, at, 0.5);
    }

    /** The ground there, from so much higher down. */
    private static Vec3 floor(CarriedMob mob, Vec3 at, double up) {
        BlockHitResult floor = mob.level().clip(new ClipContext(at.add(0, up, 0), at.add(0, -12, 0), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        return floor.getType() == HitResult.Type.BLOCK ? floor.getLocation() : at;
    }
}
