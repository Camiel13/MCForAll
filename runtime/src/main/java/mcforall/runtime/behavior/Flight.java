package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.McForAll;
import mcforall.runtime.rig.Rig;
import net.minecraft.core.BlockPos;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

/**
 * Flying: taking off with a clip, flying to a point, hovering, and landing on dry ground with a clip. The server moves
 * the creature; clients only see where it is. It keeps {@code low} blocks above the ground and climbs over what is in
 * its way. Marks: "lift" in the take-off clip leaves the ground, "touch" in the landing clip ends the flight.
 * Every state ends by itself, also when its clip is interrupted or nobody asks for anything: see {@link #descend}.
 */
public final class Flight implements Behavior {
    public enum State { GROUND, RISING, AIR, LANDING }

    private static final int CLIP_TICKS = 60, CLIP_GRACE = 20;    // how long a take-off or landing clip may take at least, and on top of its length
    private static final int LANDING_NO_PROGRESS_TICKS = 60;
    private static final double LETS_GO = 5;                 // blocks above the ground from which a clip that ends down there lets go
    private static final int MAX_LANDING_TICKS = 300;
    private static final int MAX_LAND_RETRIES = 3;
    private static final int UNRIDDEN_AIR_LIMIT = 20 * 35;
    /** Ticks between two calls of {@link #descend}. */
    static final int DESCEND_INTERVAL = 40;
    private static final int SWEEP = 18;                   // ticks that it goes on after a stoop
    private static final int ROOM = 32;                    // blocks down that it looks for a floor when it is under something
    private static final int MAX_RETURNS = 10;
    private static final double SLIDE = 0.3, AIMS = 0.15;  // of what goes another way than its nose, lost in a tick; of its speed, the most that it goes sideways while it looks at somebody

    private static final int TUCKED = 14;                  // ticks that its wings stay in after a narrow place, or they would go in and out
    private static final int BEATS = 30, GLIDES = 30;      // ticks that it beats its wings at least before it glides again, and that it glides at least, up to twice as long, when it flies level
    private static final double WEIGHT = 9.8 / 400;        // blocks per tick that falling gives, every tick
    private static final int EASY = 8;                     // ticks without a push before it holds its wings still
    private static final int LOOKS = 4;                    // ticks between two times that it looks for a way around
    private static final int FEELS = 2;                    // ticks between two times that it feels for walls
    private static final int[] AHEAD = {0, 6, 14};         // at how many ticks further on
    private static final double FOLDS = 14, SEES = 16;     // ticks before a narrow place in which its wings go in, and that it looks ahead while something drives it
    private static final int[] SKIRTS = {10, -10, 20, -20, 35, -35, 50, -50};      // degrees aside then
    private static final double EASES = 0.35;              // of those, in one tick
    private static final double CLEAR = 8;                 // blocks that it wants to be free where it goes up
    private static final double FALLS = -0.5, DEEP = 6;    // blocks per tick, and blocks above the ground: from there it catches itself
    private static final double FRONT = 5;                 // blocks that it looks ahead at least while it flies on
    private static final int PLUNGES = 240;                // ticks in which something that died in the air is down, wherever it is by then
    private static final int SLIDES = 100;                 // ticks of those that it slides at most
    private static final double LIES = 0.5;                // of the ground around it, that has to be as high as what it lies on
    private static final double DROPS = 1.3;               // blocks per tick that it comes down at most
    private static final double EDGES = 0.02;              // blocks per tick, every tick again, that it moves aside without turning

    private final CarriedMob mob;
    private final String takeoff, land;
    private final double speed;                          // blocks per tick
    private final float turn;                            // degrees per tick
    private final double low, high;
    private State state = State.GROUND;
    private boolean back;                                  // asked to come down while it was taking off: right after that
    private Vec3 goal;
    private Vec3 lastSafePos;
    private Vec3 lastDry;                                // where it last had dry ground below it: the way back from sea or void
    private double pace, height;
    private double bestGoalDistSq = Double.MAX_VALUE;
    private int waited, descending, landingClipTicks, landingNoProgressTicks, landRetries;
    private int unriddenAirTicks, returns;
    private boolean drops;                                 // it gave up on landing and has to fall
    private boolean landing, warnedNonFinite, goesOn;
    private net.minecraft.world.entity.LivingEntity watched;
    private Vec3 driven, watchedAt;
    private boolean hangs, settled;                        // its goal is where it hangs still, and it is
    private int slips;                                     // ticks in which a push is not braked
    private final boolean drifts;                          // it goes any way without turning, as a ghost
    private Vec3 aside = Vec3.ZERO;                        // away from what its wings are about to touch, 0 to 1 long
    private boolean tight;                                 // on both sides
    private int narrows;                                   // ticks that it still keeps its wings in
    private Clearance.Choice way = Clearance.Choice.STRAIGHT;          // how it goes around what stands between it and its goal
    private double drivenFar;                              // blocks that whoever drives it still wants to go that way
    private int sweeps;                                    // ticks that it still sweeps on
    private int plunges;                                   // ticks since it died in the air, while it comes down
    private Vec3 grave;                                    // where it comes down then, or null
    private int glides;                                    // ticks that it still glides, or below 0: that it still beats its wings
    private double before;                                 // blocks per tick that it went last time
    private int easy;                                      // ticks since it last had to push itself on
    private int slides;                                    // ticks that it slid off something after it died

    Flight(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        takeoff = p.text("takeoff", null);
        land = p.text("land", null);
        speed = Behaviors.clampFinite(p.number("speed", 12), 12, 0.5, 60) / 20;
        turn = (float) Behaviors.clampFinite(p.number("turn", 120), 120, 10, 720) / 20;
        low = Behaviors.clampFinite(p.number("low", 4), 4, 0.5, 64);
        drifts = p.flag("drift", false);
        high = Math.max(low, Behaviors.clampFinite(p.number("high", 14), 14, 1, 128));
        mob.flight(this);
    }

    public State state() {
        return state;
    }

    /** In the air: the server moves it, without gravity. */
    public boolean airborne() {
        return state == State.AIR || state == State.LANDING;
    }

    /** How high above the ground it was sent. */
    double above() {
        return height;
    }

    /** Look at this one instead of where it goes, or at nobody. */
    void watch(net.minecraft.world.entity.LivingEntity who) {
        watched = who;
        watchedAt = null;
    }

    /** The same for a place. */
    void watchAt(Vec3 place) {
        watched = null;
        watchedAt = place;
    }

    boolean drifts() {
        return drifts;
    }

    /** It got a push: that goes on for a moment. */
    void slip(int ticks) {
        slips = ticks;
    }

    /** How much of what goes another way than its nose it loses in a tick. */
    private double slide(double quick) {
        return slips > 0 || mob.hurtTime > 0 ? quick : SLIDE;
    }

    /** Blocks per tick that it goes sideways or backwards at most while it looks at somebody: something heavy hardly does. */
    private double asideAtMost() {
        return speed * AIMS * 5 / Math.max(5, mob.definition().heavy() * mob.getScale());
    }

    /** For this tick something else says how it moves, such as a stoop. {@code far}: blocks that it still has to go. */
    void drive(Vec3 v, double far) {
        driven = v;
        drivenFar = far;
    }

    /** After a stoop: on the way that it went, up out of it, before it listens to where it has to go again. */
    void sweep(Vec3 by) {
        Vec3 flat = by.multiply(1, 0, 1);
        double fast = flat.length();
        if (state != State.AIR || !Behaviors.finite(by) || fast < 1e-3) return;
        double on = Math.max(speed * 0.8, Steps.runsOut(fast, speed * 1.6));
        mob.setDeltaMovement(flat.scale(on / fast).add(0, Math.max(by.y, 0.12 * Math.min(1, mob.nimble() * 1.5)), 0));
        goTo(mob.position().add(flat.scale((24 * speed + Math.max(0, on - speed * 1.6) * 6) / fast)), 1, (low + high) / 2);
        sweeps = SWEEP;
    }

    /** Its mind says where it goes: it does not come down by itself for want of something to do. */
    void led() {
        unriddenAirTicks = 0;
        returns = 0;
    }

    /** Whether it falls from somewhere high, such as over an edge or because it was put in the air: then its wings catch it. */
    private boolean falls(Vec3 at) {
        if (mob.onGround() || mob.isInWater() || mob.isInLava()) drops = false;
        return !drops && !mob.onGround() && !mob.isNoAi() && !mob.isPassenger() && mob.action() == null && mob.getDeltaMovement().y < FALLS && at.y - ground(at.x, at.z) > Math.max(low, DEEP);
    }

    /** No further on after a stoop. */
    void settle() {
        sweeps = 0;
    }

    /** Into the air at once, without a clip: something else plays. */
    public void up() {
        if (state == State.GROUND && !mob.isDeadOrDying() && !mob.isRemoved()) lift();
    }

    /** Down where it is, without a clip. */
    public void down() {
        if (state != State.AIR) return;
        Vec3 at = safePosition();
        double floor = ground(at.x, at.z);
        if (!dry(at.x, at.z)) land();
        else if (at.y - floor < LETS_GO) touchDown();      // it is there, or its blow made a hole there: it falls the last bit
        else startLanding(at, new Vec3(at.x, floor, at.z), 1);
    }

    private boolean strikes() {
        for (Attack a : mob.attacks()) if (a.running(mob)) return true;
        return false;
    }

    /** Whether it still has some way to go. */
    public boolean goes() {
        return goal != null && goal.distanceToSqr(mob.position()) > 4;
    }

    public double low() {
        return low;
    }

    public double high() {
        return high;
    }

    public double speed() {
        return speed;
    }

    public void takeOff() {
        if (state != State.GROUND || mob.isDeadOrDying() || mob.isRemoved()) return;
        reset();
        back = false;
        if (takeoff != null && !strikes() && mob.play(takeoff)) state = State.RISING;
        else lift();
    }

    /** Cancel a takeoff that has not left the ground yet (for instance when a rider dismounts during RISING). */
    public void cancelTakeoff() {
        if (state != State.RISING) return;
        if (takeoff != null && takeoff.equals(mob.action())) mob.stopAction();
        touchDown();
    }

    /** Fly to a place, {@code above} blocks over the ground there, at a share of its top speed. */
    public void goTo(Vec3 at, double share, double above) {
        if (state == State.LANDING || sweeps > 0 || !Behaviors.finite(at)) return;
        double safeAbove = Behaviors.clampFinite(above, low, 0, 128);
        double safeShare = Behaviors.clampFinite(share, 0.5, 0.05, 1.5);
        height = safeAbove;
        hangs = false;
        goal = new Vec3(at.x, Math.max(at.y, ground(at.x, at.z, at.y) + safeAbove), at.z);
        pace = speed * safeShare;
    }

    /** Where it will be still when it brakes now: something heavy goes on for a while. A goal closer than that would lie behind it, and it would turn round for it. */
    private Vec3 rests() {
        Vec3 at = safePosition(), v = mob.getDeltaMovement().multiply(1, 0, 1);
        if (!Behaviors.finite(v)) return at;
        double fast = v.length(), left = Math.min(fast, speed * 1.5), far = 0, gain = mob.gains(speed);
        if (fast < 0.02) return at;
        for (int i = 0; i < 100 && left > 0.01; i++) {
            left -= Math.min(left * 0.12, gain);
            far += left;
        }
        double free = free(at.add(0, mob.getBbHeight() * 0.5, 0), v.scale(1 / fast), far + wide()) - wide();
        return at.add(v.scale(Math.clamp(free, 0, far) / fast));
    }

    /** Stay where it is, or where it comes to rest. A landing without its clip started stops and it flies again. */
    public void hover() {
        if (state == State.LANDING && landing) return;
        if (state == State.LANDING) {
            state = State.AIR;
            resetLandingTimers();
        }
        if (!hangs || goal == null || goal.distanceToSqr(mob.position()) > 400) {
            goal = rests();
            settled = false;
        } else if (!settled && (mob.getDeltaMovement().lengthSqr() < 0.0025 || goal.subtract(mob.position()).dot(Vec3.directionFromRotation(0, mob.getYRot())) < 0)) {
            goal = rests();                                // near enough: it does not go sideways or backwards for the last blocks
            settled = true;
        }
        hangs = true;
        pace = speed;
    }

    /** Come down on dry ground nearby. False when there is none: it stays in the air. */
    public boolean land() {
        if (state == State.LANDING && landing) return true;
        if (state == State.LANDING && goal != null && Behaviors.finite(goal) && goal.y <= ground(goal.x, goal.z) + 0.01) return true;
        if (state == State.LANDING) state = State.AIR;                     // its goal is not on the ground: plan again
        if (state == State.RISING) back = true;
        if (state != State.AIR) return true;
        Vec3 at = rests(), best = null;
        double most = 0;
        for (int i = 0; i < 10 && most < 1; i++) {                         // with room for its wings, when there is such a place
            double r = i == 0 ? 0 : 4 + i * 2, a = mob.getRandom().nextDouble() * Math.PI * 2;
            double x = at.x + Math.cos(a) * r, z = at.z + Math.sin(a) * r;
            if (!dry(x, z)) continue;
            Vec3 there = new Vec3(x, ground(x, z), z);
            double room = room(there);
            if (best != null && room <= most) continue;
            best = there;
            most = room;
        }
        if (best == null) return false;
        startLanding(at, best, 0.5);
        return true;
    }

    /**
     * Get down, however long that takes; call it every {@link #DESCEND_INTERVAL} ticks until it lands. On dry ground
     * nearby; else it flies back to where it last had dry ground below it; else it comes down on whatever is below, such
     * as water. Above the void it keeps flying: coming down there would kill it.
     */
    public void descend() {
        if (state != State.AIR || land()) return;
        Vec3 at = safePosition();
        if (lastDry != null && returns++ < MAX_RETURNS && lastDry.subtract(at).horizontalDistance() > 4) {
            goTo(lastDry, 1, low);
            return;
        }
        double floor = ground(at.x, at.z);
        if (floor <= mob.level().getMinY()) return;
        startLanding(at, new Vec3(at.x, floor, at.z), 0.5);
    }

    private void startLanding(Vec3 from, Vec3 to, double share) {
        hangs = false;
        goal = to;
        pace = speed * share;
        landing = false;
        resetLandingTimers();
        bestGoalDistSq = from.distanceToSqr(to);
        state = State.LANDING;
    }

    /** Every counter back to zero. */
    private void reset() {
        waited = 0;
        landing = false;
        landRetries = 0;
        unriddenAirTicks = 0;
        returns = 0;
        resetLandingTimers();
    }

    private int longest(String clip) {
        int i = clip == null ? -1 : mob.definition().clip(clip);
        return i < 0 ? CLIP_TICKS : Math.max(CLIP_TICKS, Math.round(mob.definition().clips().get(i).length() * 20) + CLIP_GRACE);
    }

    private void resetLandingTimers() {
        descending = 0;
        landingClipTicks = 0;
        landingNoProgressTicks = 0;
        bestGoalDistSq = Double.MAX_VALUE;
    }

    private void lift() {
        state = State.AIR;
        reset();
        mob.setNoGravity(true);
        rememberDry(safePosition());
        Vec3 v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        mob.setDeltaMovement(v.add(0, 0.5, 0));
        Vec3 view = mob.getViewVector(1f), from = safePosition().add(0, mob.getBbHeight() * 0.6, 0);
        if (!Behaviors.finite(view)) view = new Vec3(0, 0, 1);
        double most = free(from, view.multiply(1, 0, 1).normalize(), CLEAR);
        for (int i = 1; i < 8 && most < CLEAR; i++) {                      // not into the wall that it stands before
            Vec3 way = Vec3.directionFromRotation(0, mob.getYRot() + (i % 2 == 0 ? -45 : 45) * ((i + 1) / 2));
            double free = free(from, way, CLEAR);
            if (free <= most) continue;
            most = free;
            view = way;
        }
        goTo(safePosition().add(view.multiply(6, 0, 6)), 0.5, low);
        if (back) land();
        back = false;
    }

    private void touchDown() {
        state = State.GROUND;
        reset();
        mob.setNoGravity(false);
        mob.resetFallDistance();
        Vec3 v = mob.getDeltaMovement();
        if (!Behaviors.finite(v)) mob.setDeltaMovement(Vec3.ZERO);
        else if (!mob.isDeadOrDying()) mob.setDeltaMovement(v.x * 0.2, Math.min(v.y, 0), v.z * 0.2);
        goal = null;
    }

    private Vec3 safePosition() {
        Vec3 at = mob.position();
        if (Behaviors.finite(at)) {
            lastSafePos = at;
            return at;
        }
        if (!warnedNonFinite) {
            warnedNonFinite = true;
            McForAll.LOGGER.warn("[MCForAll] {} had a non-finite position ({}); recovering to last safe position", mob.definition().id(), at);
        }
        Vec3 fallback = Behaviors.finite(lastSafePos) ? lastSafePos : new Vec3(0.5, ground(0.5, 0.5), 0.5);
        mob.setDeltaMovement(Vec3.ZERO);
        mob.teleportTo(fallback.x, fallback.y, fallback.z);
        if (state != State.GROUND) touchDown();
        return fallback;
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip clip, String name) {
        if (state == State.RISING && clip.name().equals(takeoff) && name.equals("lift")) lift();
        if (state == State.LANDING && clip.name().equals(land) && name.equals("touch")) touchDown();
    }

    @Override
    public void tick(CarriedMob mob) {
        Vec3 at = safePosition();
        if (!Behaviors.finite(mob.getDeltaMovement())) {
            mob.setDeltaMovement(Vec3.ZERO);
        }
        if (goal != null && !Behaviors.finite(goal)) {
            goal = at;
        }
        if (plunges > 0) return;
        if ((mob.isDeadOrDying() || mob.isRemoved()) && state != State.GROUND) {
            touchDown(); // it falls
            return;
        }
        if (state == State.GROUND && mob.isNoGravity() && !mob.isNoAi()) {
            mob.setNoGravity(false);
        }
        if (state == State.GROUND && falls(at)) {
            lift();
            return;
        }
        if (state == State.RISING && (++waited > longest(takeoff) || mob.action() == null)) {
            lift();
            return;
        }
        if (state == State.AIR) {
            if (mob.tickCount % 20 == 0) rememberDry(at);
            if (mob.ridden() || mob.getTarget() != null) {
                unriddenAirTicks = 0;
                returns = 0;
            } else if (++unriddenAirTicks > UNRIDDEN_AIR_LIMIT && unriddenAirTicks % DESCEND_INTERVAL == 0) {
                descend();
            }
            return;
        }
        if (state == State.LANDING) {
            unriddenAirTicks = 0;
            descending++;
            if (landing) {
                if (++landingClipTicks > longest(land) || mob.action() == null) touchDown();
                return;
            }
            if (goal == null) {
                if (!land()) touchDown();
                return;
            }
            double floor = ground(at.x, at.z);
            if (mob.onGround() || at.y - floor < 0.05) {
                if (descending > 100 || land == null) touchDown();
                return;
            }
            double distSq = at.distanceToSqr(goal);
            if (Behaviors.finite(distSq) && distSq < bestGoalDistSq - 0.04) {
                bestGoalDistSq = distSq;
                landingNoProgressTicks = 0;
            } else {
                landingNoProgressTicks++;
            }
            if (landingNoProgressTicks > LANDING_NO_PROGRESS_TICKS || descending > MAX_LANDING_TICKS) {
                if (at.y - floor < 2.0 || ++landRetries >= MAX_LAND_RETRIES) {
                    touchDown();
                    drops = true;
                } else {
                    state = State.AIR;
                    unriddenAirTicks = UNRIDDEN_AIR_LIMIT;                 // no dry ground here: keep trying at once, not after the whole limit
                    descend();
                }
            }
        }
    }

    /** Whether it holds its wings still now: on its way down, and in turns with beats when it flies level. Not when it climbs, gets going or has no speed yet: only its wings can do that. For who has a clip "glide". */
    public boolean glides() {
        return glides > 0 && airborne() && state != State.LANDING;
    }

    private void glide(Vec3 v) {
        if (!mob.definition().moves("glide")) return;
        boolean able = state == State.AIR && Behaviors.finite(v) && v.horizontalDistance() > speed * 0.45 && v.y < speed * 0.1 && easy > 0, down = v.y < -speed * 0.1;
        if (glides < 0) glides++;
        else if (!able) glides = glides > 0 ? -BEATS : 0;
        else if (glides == 0) glides = easy < EASY ? 0 : GLIDES + mob.getRandom().nextInt(GLIDES);
        else if (--glides == 0) glides = down ? 1 : -BEATS - mob.getRandom().nextInt(BEATS);
    }

    /** What it wants, against what it has: more speed or height than it gets from falling is work for its wings. */
    private void works(Vec3 v, Vec3 want) {
        boolean falls = v.y < -speed * 0.2;
        double gains = (v.lengthSqr() - before * before) / 2 + WEIGHT * v.y;              // more than falling gives it
        before = v.length();
        easy = gains > WEIGHT * speed * 0.2 || !falls && want.horizontalDistance() > v.horizontalDistance() + speed * 0.07 || want.y > Math.max(v.y, 0) + speed * 0.07 ? 0 : Math.min(easy + 1, EASY);
    }

    /** Move one tick through the air. Called by the creature instead of walking. */
    public void travel() {
        if (plunges > 0) {
            fall();
            return;
        }
        glide(mob.getDeltaMovement());
        Vec3 at = safePosition();
        Vec3 v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        if (goal == null || !Behaviors.finite(goal)) hover();
        if (driven != null) {
            Vec3 by = skirt(at, driven);
            driven = null;
            move(by, drivenFar);
            if (by.horizontalDistance() > 0.05) face(Math.toDegrees(Math.atan2(-by.x, by.z)), turn * 2);
            return;
        }
        if (sweeps > 0 && (--sweeps == 0 || mob.horizontalCollision || state != State.AIR)) sweeps = 0;
        double fast = v.horizontalDistance();
        if (sweeps > 0 && fast > speed * 1.6) v = v.multiply(Steps.runsOut(fast, speed * 1.6) / fast, 1, Steps.runsOut(fast, speed * 1.6) / fast);
        double floor = ground(at.x, at.z);
        Vec3 want;
        if (state == State.LANDING) {
            Vec3 to = goal.subtract(at);
            double side = to.horizontalDistance();
            Vec3 horiz = side > 1e-3 && Behaviors.finite(side)
                    ? new Vec3(to.x / side, 0, to.z / side).scale(Math.min(pace, side * 0.2))
                    : Vec3.ZERO;
            double vy = side > 3 ? Math.max(-0.12, (floor + 1.5 - at.y) * 0.1) : Math.max(-0.22, (goal.y - at.y) * 0.2);
            want = new Vec3(horiz.x, vy, horiz.z);
            if (!landing && at.y - floor < 1.8 && side < 3) {
                landing = true;
                landingClipTicks = 0;
                if (land == null || strikes() || !mob.play(land)) touchDown();
            }
            if (mob.onGround() || at.y - floor < 0.05) {
                if (!landing || land == null || !land.equals(mob.action())) touchDown();      // its clip was broken off
                want = Vec3.ZERO;
            }
        } else {
            Vec3 to = goal.subtract(at);
            double d = to.length();
            want = !Behaviors.finite(d) || d < 1e-3 ? Vec3.ZERO : to.scale(Math.min(pace, d * 0.12) / d);
            if ((mob.tickCount + mob.getId()) % LOOKS == 0) round(at, to);
            if (way.aside() != 0) want = want.yRot((float) Math.toRadians(-way.aside()));
            if (way.rise() > 0) want = new Vec3(want.x, Math.max(want.y, want.horizontalDistance() * way.rise()), want.z);
        }
        // Keep clear of the ground ahead, and climb over walls
        Vec3 on = v.multiply(15, 0, 15), nose = Vec3.directionFromRotation(0, mob.getYRot());
        double far = Math.min(wide(), FRONT);
        Vec3 ahead = at.add(goesOn && on.length() < far ? nose.scale(far) : on);
        double rise = below(ahead, v) + (state == State.LANDING ? 0.5 : Math.min(low, height) * 0.6) - at.y;
        if (state != State.LANDING && rise > 0) {
            double brake = Math.clamp(1.3 - rise / 8, 0.1, 1);              // up along a high wall, and only then on
            want = new Vec3(want.x * brake, Math.max(want.y, Math.min(rise * 0.1, speed * 0.6)), want.z * brake);
        }
        if (mob.horizontalCollision) want = new Vec3(want.x * 0.5, Math.max(want.y, speed * 0.6), want.z * 0.5);
        if ((mob.tickCount + mob.getId()) % FEELS == 0) feel(at, v);
        if (aside != Vec3.ZERO) want = want.add(aside.scale(Math.max(want.horizontalDistance(), speed * 0.3)));
        if (tight && state == State.AIR && !tucks()) want = new Vec3(want.x * 0.7, want.y, want.z * 0.7);
        if (at.y > mob.level().getMaxY() - 4) want = new Vec3(want.x, Math.min(want.y, 0), want.z);
        if (at.y < mob.level().getMinY() + 2) want = new Vec3(want.x, Math.max(want.y, speed * 0.6), want.z);
        // It looks where it goes, until it hardly goes anywhere. Two borders, or it would turn to and fro around one
        double flat = want.horizontalDistance();
        goesOn = flat > (goesOn ? 0.04 : 0.1);
        if (watched != null && (watched.isRemoved() || !watched.isAlive())) watched = null;
        works(v, want);
        boolean aims = sweeps == 0 && (watched != null || watchedAt != null);
        move(drifts ? v.add(want.subtract(v).scale(0.12)) : Steps.along(mob.getYRot(), v, want, 0.12, slide(0.12), aims ? asideAtMost() : goesOn ? 0 : Math.max(flat, 1e-3), mob.gains(speed)).add(aside.scale(EDGES)));
        if (slips > 0) slips--;
        if (sweeps > 0) face(Math.toDegrees(Math.atan2(-v.x, v.z)));
        else if (watched != null && watched.position().subtract(at).horizontalDistance() < 0.8) face(mob.getYRot());        // right under it: any way is right
        else if (watched != null) face(Math.toDegrees(Math.atan2(-(watched.getX() - at.x), watched.getZ() - at.z)));
        else if (watchedAt != null) face(Math.toDegrees(Math.atan2(-(watchedAt.x - at.x), watchedAt.z - at.z)));
        else face(goesOn ? Math.toDegrees(Math.atan2(-want.x, want.z)) : faceTo());
    }

    // ---- its last way down ----

    /** It died up there, and has a clip for coming down: in the air, or on something that is too small to lie on, such as a pillar. False when it lets itself fall. */
    public boolean plunge() {
        if (!airborne() && lies(mob.position()) || !mob.definition().moves("plunge") || mob.isNoAi() || mob.isPassenger()) return false;       // what does not move cannot come down either
        reset();
        state = State.AIR;
        sweeps = narrows = glides = slides = 0;
        mob.setNoGravity(true);
        driven = null;
        plunges = 1;
        grave = grave(safePosition());
        return true;
    }

    public boolean plunges() {
        return plunges > 0;
    }

    /** Every tick in which it is dying: whether it still comes down. Whatever keeps it up there, such as a command, it does not hang there for ever. */
    public boolean comesDown() {
        if (plunges > 0 && ++waited > PLUNGES + 20) {
            plunges = 0;
            mob.liesDown();
        }
        return plunges > 0;
    }

    /** Down in one line, faster and faster, to where it can lie. */
    private void fall() {
        Vec3 at = safePosition(), v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        double floor = ground(at.x, at.z);
        boolean down = mob.onGround() || floor > mob.level().getMinY() && at.y - floor < 0.1;
        if (down && plunges < PLUNGES && slides < SLIDES && !lies(at)) {                  // half of it hangs over the edge: it goes over
            slides++;
            plunges++;
            if (slides % 20 == 1) grave = grave(at);
            Vec3 off = grave == null ? Vec3.directionFromRotation(0, mob.getYRot()) : grave.subtract(at).multiply(1, 0, 1);
            if (off.lengthSqr() < 1) off = Vec3.directionFromRotation(0, mob.getYRot());
            move(v.multiply(0.8, 0, 0.8).add(off.normalize().scale(0.07)).add(0, mob.horizontalCollision ? 0.4 : -0.05, 0));
            return;
        }
        if (++plunges > PLUNGES || mob.onGround() || floor > mob.level().getMinY() && at.y - floor < 0.1 || at.y < mob.level().getMinY()) {
            plunges = 0;
            touchDown();
            mob.setDeltaMovement(mob.getDeltaMovement().multiply(0.4, 0, 0.4));
            mob.liesDown();
            return;
        }
        // Against a wall, or over the edge of what it slid off: straight down along it
        Vec3 to = grave == null || mob.horizontalCollision || slides > 0 && at.y - grave.y > grave.subtract(at).horizontalDistance() * 1.5 ? new Vec3(v.x, -8, v.z) : grave.subtract(at).add(0, -0.5, 0);
        double fast = Math.min(DROPS, Math.max(v.length(), 0.2) + 0.03), quick = Math.min(0.25, 0.04 + plunges * 0.004);
        Vec3 way = to.lengthSqr() < 1e-4 ? new Vec3(0, -1, 0) : to.normalize();
        move(v.add(way.scale(fast).subtract(v).scale(quick)));
        if (v.horizontalDistance() > 0.12) face(Math.toDegrees(Math.atan2(-v.x, v.z)));
    }

    /** Flat ground with room for its wings, rather ahead of it and about as far on as it is high. Null when there is only sea or void. */
    private Vec3 grave(Vec3 at) {
        double high = Math.clamp(at.y - ground(at.x, at.z), 0, 40), best = 0.35, second = 0.35;
        Vec3 found = null, other = null;
        for (Vec3 from : lastDry == null ? new Vec3[]{at} : new Vec3[]{at, lastDry}) {
            for (int turn = 0; turn < 360; turn += 30) {
                for (double far : new double[]{0, high * 0.5, high * 0.9, high * 1.4 + 6, high + wide()}) {
                    if (far == 0 && turn > 0) continue;
                    Vec3 there = from.add(Vec3.directionFromRotation(0, mob.getYRot() + turn).scale(far));
                    if (!dry(there.x, there.z)) continue;
                    double y = ground(there.x, there.z), good = flat(there.x, there.z, y) - Math.min(turn, 360 - turn) / 500.0 - Math.abs(far - high * 0.9) / 120;
                    if (good <= best || y > at.y + 1) continue;
                    Vec3 down = new Vec3(there.x, y, there.z);
                    if (passes(at, down)) {
                        best = good;
                        found = down;
                    } else if (good > second) {            // something is in the way: only when there is nothing else
                        second = good;
                        other = down;
                    }
                }
            }
            if (found != null || other != null) return found != null ? found : other;
        }
        return lastDry == null ? null : new Vec3(lastDry.x, ground(lastDry.x, lastDry.z), lastDry.z);
    }

    /** Whether nothing that sticks up, such as a pillar, is in its way when it comes down there. */
    private boolean passes(Vec3 at, Vec3 there) {
        double half = mob.getBbWidth() / 2 + 1;
        Vec3 way = there.subtract(at), side = new Vec3(-way.z, 0, way.x);
        side = side.lengthSqr() < 1e-4 ? new Vec3(half, 0, 0) : side.normalize().scale(half);
        for (int i = 1; i < 10; i++) {
            Vec3 p = at.add(way.scale(i / 10.0));
            for (int s = -1; s <= 1; s++) if (ground(p.x + side.x * s, p.z + side.z * s, p.y) > p.y + 1) return false;
        }
        return true;
    }

    /** Whether there is enough ground around it to lie on, as high as what it rests on: its middle can hang beside that. */
    private boolean lies(Vec3 at) {
        return flat(at.x, at.z, at.y) >= LIES;
    }

    /** How much of the ground around a place is as high as that place itself, 0 to 1. */
    private double flat(double x, double z, double y) {
        int same = 0;
        for (int i = 0; i < 16; i++) {
            Vec3 out = Vec3.directionFromRotation(0, i * 45).scale(wide() * (i < 8 ? 0.4 : 0.9));
            if (Math.abs(ground(x + out.x, z + out.z) - y) < 2.5) same++;
        }
        return same / 16.0;
    }

    /** Around what stands between it and its goal, with room for its wings: see {@link Clearance}. */
    private void round(Vec3 at, Vec3 to) {
        double d = to.horizontalDistance();
        Clearance.Choice last = way;
        way = Clearance.Choice.STRAIGHT;
        if (!Behaviors.finite(d) || d < wide() * 0.5 + 2) return;
        way = ways().choose(at, mob.getYRot(), Math.toDegrees(Math.atan2(-to.x, to.z)), d, wide(), slim(), last);
        folds(way);
    }

    /** Its wings go in shortly before they have to. */
    private void folds(Clearance.Choice c) {
        if (c.folds() >= 0 && c.folds() < Math.max(FOLDS * mob.getDeltaMovement().horizontalDistance(), 4)) narrows = Math.max(narrows, TUCKED);
    }

    private Clearance ways() {
        return new Clearance(mob, turn * 0.8 / Math.max(0.1, Math.max(mob.getDeltaMovement().horizontalDistance(), speed * 0.7)));
    }

    /** What drives it sees only its enemy. A little aside when a wing would touch something on the way there. */
    private Vec3 skirt(Vec3 at, Vec3 by) {
        double fast = by.horizontalDistance();
        if (fast < speed * 0.4 || !Behaviors.finite(by)) return by;
        double look = Math.min(drivenFar, fast * SEES), yaw = Math.toDegrees(Math.atan2(-by.x, by.z));
        Clearance ways = ways();
        double rise = Math.clamp(by.y / fast, -1, 1), most = ways.reach(at, yaw, yaw, rise, wide(), look);
        if (most >= look) return by;
        int best = 0;
        for (int aside : SKIRTS) {
            double free = ways.reach(at, yaw, yaw + aside, rise, wide(), look);
            if (free <= most + 3) continue;
            most = free;
            best = aside;
        }
        return best == 0 ? by : by.yRot((float) Math.toRadians(-best * EASES));
    }

    /** Whether nothing stands in the way of its wings on the line between two places. */
    boolean fits(Vec3 from, Vec3 to) {
        return ways().straight(from, to, wide());
    }

    /** How far its wings reach from its middle when it holds them in, or 0 when it has no clip for that. */
    private double slim() {
        return mob.definition().moves("narrow") ? mob.getBbWidth() / 2 + mob.definition().tucked() * mob.getScale() : 0;
    }

    /** How far its wings, or whatever sticks out, reach from its middle. */
    private double wide() {
        return mob.getBbWidth() / 2 + mob.definition().span() * mob.getScale();
    }

    /** Whether there is room for its wings beside it and where it will be in a moment. When not, it keeps away from that side, and between two walls it looks for more room higher up. */
    private void feel(Vec3 at, Vec3 v) {
        aside = Vec3.ZERO;
        tight = false;
        narrows = Math.max(0, narrows - FEELS);
        double wide = wide() + 0.5;
        if (wide - mob.getBbWidth() / 2 < 1.2) return;
        double r = Math.toRadians(mob.getYRot()), y = at.y + mob.getBbHeight() * 0.6;
        Vec3 left = new Vec3(Math.cos(r), 0, Math.sin(r)), on = v.multiply(1, 0, 1);
        double a = wide, b = wide;
        for (int ticks : AHEAD) {
            Vec3 there = new Vec3(at.x, y, at.z).add(on.scale(ticks));
            a = Math.min(a, free(there, left, wide));
            b = Math.min(b, free(there, left.scale(-1), wide));
        }
        if (a >= wide && b >= wide) return;
        aside = left.scale(Math.clamp((a - b) / wide * 1.5, -1, 1));
        tight = a < wide && b < wide;
        if (tight) narrows = TUCKED;
        if (!tight || state != State.AIR || goal == null || way != Clearance.Choice.STRAIGHT) return;
        for (int up = 3; up <= 12; up += 3) {
            Vec3 above = new Vec3(at.x, y + up, at.z);
            if (free(above, left, wide) < wide || free(above, left.scale(-1), wide) < wide) continue;
            goal = new Vec3(goal.x, Math.max(goal.y, at.y + up), goal.z);
            return;
        }
    }

    /** Whether it has a clip for between two walls, and is there now. */
    public boolean tucks() {
        return narrows > 0 && airborne() && mob.definition().moves("narrow");
    }

    /** How far it is from here to something solid, at most {@code most}. */
    private double free(Vec3 from, Vec3 way, double most) {
        BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos();
        for (double d = 0; d < most; d = Math.min(most, d + 0.9)) {
            p.set(from.x + way.x * d, from.y, from.z + way.z * d);
            if (!mob.level().getBlockState(p).getCollisionShape(mob.level(), p).isEmpty()) return d;
            if (d + 0.01 > most - 0.9 && d > 0) break;
        }
        return most;
    }

    /** How much of the room that it needs there is around a place, 0 to 1. */
    double room(Vec3 at) {
        double wide = wide(), least = wide;
        for (int i = 0; i < 8 && least > 0; i++) least = Math.min(least, free(at.add(0, mob.getBbHeight() * 0.6, 0), Vec3.directionFromRotation(0, i * 45), wide));
        return least / wide;
    }

    /** The highest ground under its body there, up to its corners. */
    private double box(double x, double z) {
        double half = mob.getBbWidth() * 0.5, most = ground(x, z);
        for (int i = 0; i < 4; i++) most = Math.max(most, ground(x + (i % 2 == 0 ? half : -half), z + (i < 2 ? half : -half)));
        return most;
    }

    /** The highest ground under its body and under both wings. */
    private double below(Vec3 at, Vec3 way) {
        double wide = wide(), flat = way.horizontalDistance();
        if (wide < 1) return ground(at.x, at.z);
        double most = under(at.x, at.z);
        double x = flat < 1e-3 ? Math.cos(Math.toRadians(mob.getYRot())) : -way.z / flat, z = flat < 1e-3 ? Math.sin(Math.toRadians(mob.getYRot())) : way.x / flat;
        for (double s : new double[]{-1, -0.5, 0.5, 1}) most = Math.max(most, under(at.x + x * wide * s, at.z + z * wide * s));
        return most;
    }

    /** The ground there, but not the top of something that it goes around. */
    private double under(double x, double z) {
        double floor = ground(x, z);
        return floor > mob.getY() + mob.getBbHeight() && way != Clearance.Choice.STRAIGHT && way.rise() == 0 && way.free() > wide() ? mob.level().getMinY() : floor;
    }

    /** Fly as a rider steers: forward where the rider looks, jump to climb, back to sink and land. */
    public void steer(Input input, float yaw, float pitch, double share) {
        if (!Float.isFinite(yaw) || !Float.isFinite(pitch)) return;
        glide(mob.getDeltaMovement());
        if (state == State.LANDING && !landing && input.jump()) {
            state = State.AIR;   // jump breaks off a landing
            resetLandingTimers();
            landRetries = 0;
            goal = safePosition();
        }
        if (state == State.LANDING || state == State.RISING) {
            if (state == State.LANDING) travel();
            return;
        }
        double safeShare = Behaviors.clampFinite(share, 1, 0.05, 2.0);
        double fast = speed * safeShare * (input.sprint() ? 1.5 : 1);
        Vec3 look = Vec3.directionFromRotation(Math.clamp(pitch, -50, 50), yaw);
        Vec3 want = input.forward() ? look.scale(fast) : input.backward() ? new Vec3(0, -fast * 0.6, 0) : Vec3.ZERO;
        if (input.jump()) want = new Vec3(want.x, Math.max(want.y, 0) + fast * 0.6, want.z);
        Vec3 at = safePosition();
        Vec3 v = Behaviors.finite(mob.getDeltaMovement()) ? mob.getDeltaMovement() : Vec3.ZERO;
        double floor = ground(at.x, at.z);
        if (want.y < 0 && at.y - floor < 2.2 && dry(at.x, at.z)) {   // close to the ground and going down: land here
            startLanding(at, new Vec3(at.x, floor, at.z), 0.3);
            return;
        }
        if (mob.horizontalCollision) want = want.add(0, fast * 0.5, 0);
        if (at.y > mob.level().getMaxY() - 4) want = new Vec3(want.x, Math.min(want.y, 0), want.z);
        if (at.y < mob.level().getMinY() + 2) want = new Vec3(want.x, Math.max(want.y, speed * 0.6), want.z);
        works(v, want);
        move(drifts ? v.add(want.subtract(v).scale(0.15)) : Steps.along(mob.getYRot(), v, want, 0.15, slide(0.15), input.forward() ? 0 : 1, mob.gains(speed)));
        if (slips > 0) slips--;
        face(yaw);
        goal = safePosition();
        hangs = false;
    }

    private void move(Vec3 v) {
        move(v, Double.MAX_VALUE);
    }

    /** {@code far}: blocks that it still goes that way. */
    private void move(Vec3 v, double far) {
        if (!Behaviors.finite(v)) {
            mob.setDeltaMovement(Vec3.ZERO);
            return;
        }
        if (airborne() && plunges == 0) v = Steps.over(safePosition(), v, far, Math.max(1.2, mob.getBbHeight() * 0.5), this::box);
        mob.setDeltaMovement(v);
        mob.move(MoverType.SELF, v);
        mob.resetFallDistance();
        safePosition();
    }

    private double faceTo() {
        return mob.getTarget() != null && Behaviors.finite(mob.getTarget().position())
                ? Math.toDegrees(Math.atan2(-(mob.getTarget().getX() - mob.getX()), mob.getTarget().getZ() - mob.getZ()))
                : mob.getYRot();
    }

    private void face(double yaw) {
        face(yaw, turn);
    }

    private void face(double yaw, float turn) {
        if (!Behaviors.finite(yaw)) return;
        float now = Float.isFinite(mob.getYRot()) ? mob.getYRot() : (float) yaw;
        float to = mob.steer(now, (float) yaw, turn);
        mob.setYRot(to);
        mob.setYBodyRot(to);
    }

    private double ground(double x, double z) {
        return ground(x, z, mob.getY());
    }

    /** The floor for something that is at this height: what is above it, such as a tree or a roof, is none. Something massive at this height is: it has to go over that. */
    private double ground(double x, double z, double y) {
        if (!Behaviors.finite(x) || !Behaviors.finite(z)) return mob.level().getMinY();
        int bx = Mth.floor(x), bz = Mth.floor(z);
        if (!mob.level().hasChunkAt(BlockPos.containing(bx, mob.level().getMinY(), bz))) return mob.getY();
        int top = mob.level().getHeight(Heightmap.Types.MOTION_BLOCKING, bx, bz);
        if (top <= y + 1) return top;
        BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos(bx, Mth.floor(y + mob.getBbHeight() * 0.5), bz);
        for (int i = 0; i < ROOM && p.getY() >= mob.level().getMinY(); i++, p.move(0, -1, 0)) {
            BlockState s = mob.level().getBlockState(p);
            if (!s.getFluidState().isEmpty() || !s.getCollisionShape(mob.level(), p).isEmpty()) return i == 0 ? top : p.getY() + 1;
        }
        return p.getY();
    }
    private void rememberDry(Vec3 at) {
        if (dry(at.x, at.z)) lastDry = at;
    }

    /** Something that it does not come down in: water and lava, unless it swims in that. */
    private boolean wet(BlockPos at) {
        FluidState fluid = mob.level().getFluidState(at);
        return !fluid.isEmpty() && !(mob.swim() != null && mob.swim().swimsIn(fluid));
    }

    /** Ground without water or lava under the whole body. */
    private boolean dry(double x, double z) {
        if (!Behaviors.finite(x) || !Behaviors.finite(z)) return false;
        double half = mob.getBbWidth() / 2;
        for (double dx : new double[]{-half, 0, half}) {
            for (double dz : new double[]{-half, 0, half}) {
                BlockPos col = BlockPos.containing(x + dx, mob.level().getMinY(), z + dz);
                if (!mob.level().hasChunkAt(col)) return false;
                BlockPos top = BlockPos.containing(x + dx, ground(x + dx, z + dz) - 1, z + dz);
                if (wet(top) || wet(top.above()) || top.getY() <= mob.level().getMinY()) return false;
            }
        }
        return true;
    }

    @Override
    public void save(ValueOutput out) {
        out.putBoolean("mcforall_flying", airborne());
    }

    @Override
    public void load(ValueInput in) {
        reset();
        if (in.getBooleanOr("mcforall_flying", false) && !mob.isDeadOrDying()) {
            state = State.AIR;
            mob.setNoGravity(true);
            goal = safePosition();
        } else {
            state = State.GROUND;
            goal = null;
        }
    }
}
