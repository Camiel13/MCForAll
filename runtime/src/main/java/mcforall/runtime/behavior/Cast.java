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
    private static final double MOST = 4;                  // blocks per tick that a leap may go at

    /** {@code every}: ticks between two times, or 0 for once. {@code leap}: it is at that place at the mark {@code until}. {@code dash}: blocks per tick. */
    private record Step(List<String> marks, String until, int every, String to, String from, boolean leap, double dash, String flag, Deed deed) {}

    /** A step that goes on. {@code way}: where a dash goes. */
    private static final class Going {
        private final Set<LivingEntity> done = new HashSet<>();
        private Vec3 way = Vec3.ZERO;
        private int age;
    }

    private final double near, far;
    private final List<Step> steps = new ArrayList<>();
    private final Going[] going;
    private final boolean moves;                       // it leaps or dashes, which needs ground under it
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
                    Deed.number(o, "dash") / 20, Deed.text(o, "flag"), Deed.of(o)));
        }
        going = new Going[steps.size()];
        moves = steps.stream().anyMatch(s -> s.leap() || s.dash() != 0);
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
        return super.ready(mob) && (!moves || !(mob.flight() != null && mob.flight().airborne()) && !mob.swimming());
    }

    @Override
    public void start(CarriedMob mob) {
        super.start(mob);
        spot = ground(mob);
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip c, String name) {
        if (clip == null || !clip.equals(c.name()) || mob.isDeadOrDying() || mob.isRemoved() || !(mob.level() instanceof ServerLevel level)) return;
        for (int i = 0; i < going.length; i++) {
            Step s = steps.get(i);
            if (going[i] != null && name.equals(s.until())) end(mob, i);
            if (s.marks().contains(name)) begin(mob, level, c, name, i);
        }
    }

    private void begin(CarriedMob mob, ServerLevel level, Rig.Clip c, String name, int i) {
        Step s = steps.get(i);
        if (s.flag() != null) mob.setFlag(s.flag().replace("!", ""), !s.flag().startsWith("!"));
        Deed.Aim aim = aim(mob, s), hand = hand(mob, s, aim);
        Going g = s.until() == null ? null : new Going();
        s.deed().run(mob, level, aim, hand, g == null ? null : g.done);
        going[i] = g;
        if (g == null) return;
        g.way = hand.way().multiply(1, 0, 1).normalize();
        if (s.leap()) leap(mob, aim, Math.max(2, Math.round((c.marks().get(s.until()) - c.marks().get(name)) * 20)));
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
                end(mob, i);
                continue;
            }
            Step s = steps.get(i);
            if (s.leap()) mob.resetFallDistance();
            else if (s.dash() != 0) dash(mob, s, g);
            if (s.every() > 0 && g.age % s.every() == 0) {
                Deed.Aim aim = aim(mob, s);
                s.deed().run(mob, level, aim, hand(mob, s, aim), null);
            } else if (s.every() == 0 && s.deed().radius() > 0 && s.deed().touches()) {        // whoever comes near while it goes on, once each
                Deed.Aim aim = aim(mob, s);
                s.deed().touch(mob, level, aim, hand(mob, s, aim).way(), g.done);
            }
        }
        if (!on) spot = null;
    }

    private void end(CarriedMob mob, int i) {
        Step s = steps.get(i);
        going[i] = null;
        if (!s.leap() && s.dash() == 0) return;
        mob.setDeltaMovement(mob.getDeltaMovement().multiply(0, 1, 0));
        mob.resetFallDistance();
    }

    private static void dash(CarriedMob mob, Step s, Going g) {
        mob.setDeltaMovement(g.way.x * s.dash(), mob.getDeltaMovement().y, g.way.z * s.dash());
    }

    /** Off the ground, so that it comes down at that place after so many ticks. */
    private static void leap(CarriedMob mob, Deed.Aim to, int ticks) {
        if (mob.flight() != null && mob.flight().airborne() || mob.swimming()) return;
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
        if (s.to().equals("self")) return new Deed.Aim(from, mob.getViewVector(1f), mob);
        if (s.to().equals("spot")) {
            if (spot == null) spot = ground(mob);
            return new Deed.Aim(spot, new Vec3(0, 1, 0), null);
        }
        LivingEntity t = target(mob);
        Vec3 view = looker(mob).getViewVector(1f);
        Vec3 to = t != null ? t.getBoundingBox().getCenter() : from.add(view.scale(far));
        BlockHitResult wall = mob.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        if (wall.getType() == HitResult.Type.BLOCK) return new Deed.Aim(wall.getLocation(), Vec3.atLowerCornerOf(wall.getDirection().getUnitVec3i()), null);
        return new Deed.Aim(to, t == null ? view : to.subtract(from).normalize(), t);
    }

    /** Where things leave from, and the way that goes: to its enemy, or else where it looks. */
    private Deed.Aim hand(CarriedMob mob, Step s, Deed.Aim aim) {
        Vec3 from = origin(mob, s);
        LivingEntity t = target(mob);
        Vec3 way = s.to().equals("self") ? t == null ? null : t.getBoundingBox().getCenter().subtract(from) : aim.at().subtract(from);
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
        BlockHitResult floor = mob.level().clip(new ClipContext(at.add(0, 0.5, 0), at.add(0, -12, 0), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        return floor.getType() == HitResult.Type.BLOCK ? floor.getLocation() : at;
    }
}
