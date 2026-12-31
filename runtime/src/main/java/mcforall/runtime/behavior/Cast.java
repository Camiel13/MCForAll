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
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * An attack that a project puts together itself: at the marks of its clip it does what its steps say (see {@link Deed}), once, or from one mark until another. A step is for
 * its enemy, for itself, or for the spot where its enemy stood when the clip began, which gives them a chance to get away.
 */
final class Cast extends Attack {
    private static final Vec3 UP = new Vec3(0, 1, 0);
    private static final double RUNS = 0.45;               // blocks per tick: nobody is led further than who sprints and jumps
    private static final double MOST = 4, FASTEST = 3.6;   // blocks per tick that a leap may go at, and a stoop through the air: it has to be down at its mark, also from high up
    private static final double LEVELING = 0.42;           // blocks per tick that it loses of its speed down, every tick, at the end of one
    private static final double LEVELS = 0.7;              // of the time of a dive, in which it is down: it comes out of it along the ground, and not in one tick

    /** {@code every}: ticks between two times, or 0 for once. {@code leap}: it is at that place at the mark {@code until}. {@code dash}: blocks per tick. {@code climb}: blocks up. {@code each}: for
     * every player within so many blocks, or 0 for its enemy alone. {@code wave}: blocks per tick that the {@code ring}, what others feel of it, runs out over the ground. {@code cone}: degrees in front
     * of it, 0 is all around. {@code again}: the spot is where its enemy is now. {@code hold}: the locator at which it holds whom it reaches.
     * {@code lead}: seconds that its enemy goes on to the new spot. {@code chase}: blocks per tick that the spot goes after them. {@code above}: blocks over its target that a leap through the air ends.
     * {@code apart}: who stands nearer than that to another shares the spot of that one.
     * {@code sight}: from how far a player whom it holds sees it, see {@link mcforall.runtime.Held}.
     * {@code to}: "look" is the first block that its locator looks at. */
    private record Step(List<String> marks, String until, int every, String to, String from, boolean leap, double dash, double climb, String flag, String fly, boolean holds, Deed deed,
                        double ahead, double aside, boolean line, boolean cover, double each, double wave, Deed ring, double cone, boolean again, String hold,
                        double lead, double chase, double above, double sight, double apart) {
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

    /** A wave on its way. */
    private static final class Ring {
        private final Set<LivingEntity> done = new HashSet<>();
        private final Step step;
        private final Vec3 middle, way;
        private double far;

        private Ring(Step step, Vec3 middle, Vec3 way) {
            this.step = step;
            this.middle = middle;
            this.way = way;
        }
    }

    private final double near, far;
    private final List<Ring> rings = new ArrayList<>();
    private final Map<LivingEntity, Vec3> spots = new LinkedHashMap<>();          // where each of the players was when the clip began
    private final Set<LivingEntity> shares = new HashSet<>();               // who stood right beside another one of them
    private final List<Step> steps = new ArrayList<>();
    private final Going[] going;
    private final boolean stays;                       // it was told to stay where it is and not to turn along
    private final boolean warns;                       // that, or some of it is shown at its own feet
    private boolean held;
    private boolean lies;                              // it came down on the ground, and nothing that follows is for its enemy: it stays as it came down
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
            Deed deed = Deed.of(o);
            double wave = o.has("wave") ? Deed.number(o, "wave") / 20 : 0;
            steps.add(new Step(marks, Deed.text(o, "until"), (int) Math.round(Deed.number(o, "every") * 20), Deed.text(o, "to"), Deed.text(o, "from"), o.get("leap").getAsBoolean(),
                    Deed.number(o, "dash") / 20, o.has("climb") ? Deed.number(o, "climb") : 0, Deed.text(o, "flag"), Deed.text(o, "fly"),
                    "self".equals(Deed.text(o, "to")) && Deed.text(o, "effect") != null && "feet".equals(Deed.text(o, "at")), wave > 0 ? deed.harmless() : deed,
                    o.has("ahead") ? Deed.number(o, "ahead") : 0, o.has("aside") ? Deed.number(o, "aside") : 0, o.has("line"), o.has("cover"), o.has("each") ? Deed.number(o, "each") : 0, wave, deed,
                    o.has("cone") ? Deed.number(o, "cone") : 0, o.has("again"), Deed.text(o, "hold"),
                    o.has("lead") ? Deed.number(o, "lead") : 0, o.has("chase") ? Deed.number(o, "chase") / 20 : 0, o.has("above") ? Deed.number(o, "above") : 0, o.has("sight") ? Deed.number(o, "sight") : -1, o.has("apart") ? Deed.number(o, "apart") : 0));
        }
        going = new Going[steps.size()];
        stays = p.json().has("stays");
        warns = stays || steps.stream().anyMatch(Step::holds);
        aims = steps.stream().anyMatch(Cast::aims) || at != null;
    }

    private static boolean aims(Step s) {
        return !s.to().equals("self") || s.dash() != 0 || s.from() != null;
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
        return held || lies;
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
        held = stays;
        lies = false;
        look(mob, 0);
    }

    /** Where its enemy and the others are now is the spot, or where they will be so many seconds later when they go on like this. */
    private void look(CarriedMob mob, double lead) {
        spot = ground(mob);
        LivingEntity t = lead > 0 ? target(mob) : null;
        if (t != null) spot = floor(mob, t.position().add(walks(t, lead)), 1.5);
        spots.clear();
        shares.clear();
        double most = steps.stream().mapToDouble(Step::each).max().orElse(0);
        if (most > 0) for (LivingEntity e : everyone(mob, most)) spots.put(e, floor(mob, lead > 0 ? e.position().add(walks(e, lead)) : e.position(), lead > 0 ? 1.5 : 0.5));
        double apart = steps.stream().mapToDouble(Step::apart).max().orElse(0);
        if (apart > 0 && spots.size() > 1) shares.addAll(together(spots, target(mob), apart));
    }

    /** Who needs no spot of their own: another one is within {@code apart} blocks. {@code first} always keeps theirs. */
    static <T> Set<T> together(Map<T, Vec3> spots, T first, double apart) {
        List<T> own = new ArrayList<>();
        if (spots.containsKey(first)) own.add(first);
        Set<T> out = new HashSet<>();
        for (T e : spots.keySet()) {
            if (e == first) continue;
            if (own.stream().anyMatch(o -> spots.get(o).distanceToSqr(spots.get(e)) < apart * apart)) out.add(e);
            else own.add(e);
        }
        return out;
    }

    /** How far somebody goes in so many seconds. */
    private static Vec3 walks(LivingEntity e, double seconds) {
        Vec3 v = e.getKnownMovement().multiply(1, 0, 1);
        double fast = v.length();
        return !Behaviors.finite(v) || fast < 0.02 ? Vec3.ZERO : v.scale(Math.min(fast, RUNS) / fast * seconds * 20);
    }

    /** The spots go after whoever they are for. */
    private void chase(CarriedMob mob, double far) {
        LivingEntity t = target(mob);
        if (t != null && spot != null) spot = after(mob, spot, t, far);
        spots.replaceAll((e, at) -> e.isAlive() ? after(mob, at, e, far) : at);
    }

    private static Vec3 after(CarriedMob mob, Vec3 at, LivingEntity e, double far) {
        Vec3 way = e.position().subtract(at);
        double left = way.horizontalDistance();
        if (left < 1e-3) return at;
        double share = Math.min(1, far / left);
        return floor(mob, new Vec3(at.x + way.x * share, Math.max(at.y, at.y + way.y * share), at.z + way.z * share), 1.5);
    }

    /** Every player so near that it may hurt, and its enemy. */
    private List<LivingEntity> everyone(CarriedMob mob, double within) {
        List<LivingEntity> all = new ArrayList<>();
        for (net.minecraft.world.entity.player.Player p : mob.level().players()) {
            if (p.isAlive() && !p.isSpectator() && !p.isCreative() && p.distanceToSqr(mob) <= within * within && !Deed.spares(mob, p)) all.add(p);
        }
        LivingEntity t = target(mob);
        if (t != null && !all.contains(t)) all.add(t);
        return all;
    }

    /** What a step is for at this moment: one place or somebody, or as many as there are players. */
    private List<Deed.Aim> aims(CarriedMob mob, Step s) {
        return s.each() <= 0 ? List.of(aim(mob, s, null)) : everyone(mob, s.each()).stream().filter(e -> !s.to().equals("spot") || !shares.contains(e)).map(e -> aim(mob, s, e)).toList();
    }

    @Override
    public void mark(CarriedMob mob, Rig.Clip c, String name) {
        if (clip == null || !clip.equals(c.name()) || mob.isDeadOrDying() || mob.isRemoved() || !(mob.level() instanceof ServerLevel level)) return;
        for (int i = 0; i < going.length; i++) {
            Step s = steps.get(i);
            if (going[i] != null && name.equals(s.until())) end(mob, i, lands(name));
            if (s.marks().contains(name)) begin(mob, level, c, name, i);
        }
    }

    /** Whether it comes down on the ground at that mark. */
    private boolean lands(String mark) {
        return steps.stream().anyMatch(o -> "down".equals(o.fly()) && o.marks().contains(mark));
    }

    private void begin(CarriedMob mob, ServerLevel level, Rig.Clip c, String name, int i) {
        Step s = steps.get(i);
        held |= s.holds();
        if ("down".equals(s.fly())) lies = steps.stream().noneMatch(o -> aims(o) && o.marks().stream().anyMatch(m -> c.marks().getOrDefault(m, 0f) > c.marks().get(name)));
        if (s.again()) look(mob, s.lead());
        if (s.flag() != null) mob.setFlag(s.flag().replace("!", ""), !s.flag().startsWith("!"));
        Deed.Aim aim = aim(mob, s, null), hand = hand(mob, s, aim);
        Going g = s.until() == null ? null : new Going();
        run(mob, level, s, g == null ? null : g.done);
        if (s.hold() != null) take(mob, level, s);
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

    private void run(CarriedMob mob, ServerLevel level, Step s, Set<LivingEntity> done) {
        for (Deed.Aim to : aims(mob, s)) {
            Deed.Aim hand = hand(mob, s, to);
            (s.to().equals("look") && looks(mob, s).getType() != HitResult.Type.BLOCK ? s.deed().nowhere() : s.deed()).run(mob, level, to, hand, done, reach(mob, s, hand));
            if (s.wave() > 0) rings.add(new Ring(s, to.who() == mob ? floor(mob, mob.position(), 1) : to.at(), ahead(mob)));
        }
    }

    /** Hold whom it reaches: its enemy when that is near enough, or else who is nearest. */
    private void take(CarriedMob mob, ServerLevel level, Step s) {
        Vec3 at = mob.locator(s.hold());
        if (!Behaviors.finite(at) || mob.held() != null) return;
        double within = s.deed().radius();
        LivingEntity best = null;
        double nearest = within * within;
        for (LivingEntity e : level.getEntitiesOfClass(LivingEntity.class, new net.minecraft.world.phys.AABB(at, at).inflate(within), e -> e != mob && e.isAlive() && !e.isSpectator()
                && !(e instanceof net.minecraft.world.entity.player.Player p && p.isCreative()) && !(e instanceof CarriedMob m && !m.definition().alive()) && !Deed.spares(mob, e))) {
            double d = e == mob.getTarget() ? -1 : e.getBoundingBox().distanceToSqr(at);
            if (e == mob.getTarget() && e.getBoundingBox().distanceToSqr(at) > within * within || d > nearest) continue;
            nearest = d;
            best = e;
        }
        if (best != null) mob.hold(best, s.hold(), s.sight());
    }

    /** The waves run on, also when its clip is over. */
    private void waves(CarriedMob mob) {
        if (rings.isEmpty()) return;
        if (mob.isRemoved() || !(mob.level() instanceof ServerLevel level)) {
            rings.clear();
            return;
        }
        for (Ring r : rings) {
            double from = Math.max(0, r.far - 0.4);
            r.far = Math.min(r.step.ring().radius(), r.far + r.step.wave());
            r.step.ring().ring(r.far).touch(mob, level, new Deed.Aim(r.middle, UP, null), r.way, r.done, new Deed.Reach(null, r.step.cover(), r.way, r.step.cone(), from));
        }
        rings.removeIf(r -> r.far >= r.step.ring().radius());
    }

    @Override
    public void tick(CarriedMob mob) {
        super.tick(mob);
        waves(mob);
        boolean on = running(mob) && !mob.isDeadOrDying() && !mob.isRemoved();
        for (int i = 0; i < going.length; i++) {
            Going g = going[i];
            if (g == null) continue;
            if (!on || !(mob.level() instanceof ServerLevel level) || ++g.age > maxRunTicks(mob)) {
                end(mob, i, false);
                continue;
            }
            Step s = steps.get(i);
            if (s.chase() > 0) chase(mob, s.chase());
            if (s.leap()) {
                mob.resetFallDistance();
                if (free(mob)) stoop(mob, aim(mob, s, null), Math.max(1, g.lasts - g.age), g.age, s.above(), lands(s.until()));
            }
            else if (s.dash() != 0) dash(mob, s, g);
            else if (s.climb() != 0 && free(mob)) climb(mob, g);
            if (s.every() > 0 && g.age % s.every() == 0) {
                run(mob, level, s, null);
            } else if (s.every() == 0 && s.deed().radius() > 0 && s.deed().touches()) {        // whoever comes near while it goes on, once each
                for (Deed.Aim to : aims(mob, s)) {
                    Deed.Aim hand = hand(mob, s, to);
                    s.deed().touch(mob, level, to, hand.way(), g.done, reach(mob, s, hand));
                }
            }
        }
        if (!on) {
            spot = null;
            spots.clear();
            held = lies = false;
        }
    }

    /** {@code lands}: it comes down on the ground now, so it does not sweep up again. */
    private void end(CarriedMob mob, int i, boolean lands) {
        Step s = steps.get(i);
        going[i] = null;
        if (s.hold() != null) mob.letGo(null, 0);
        if (!s.leap() && s.dash() == 0) return;
        if (s.above() > 0 && free(mob)) mob.setDeltaMovement(mob.getDeltaMovement().multiply(0.5, 0.3, 0.5));            // it ends there
        else if (lands && mob.flight() != null && mob.flight().airborne()) mob.setDeltaMovement(mob.getDeltaMovement().multiply(0.4, 1, 0.4));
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

    /** {@code far}: blocks that it still has to go that way. */
    private static void drive(CarriedMob mob, Vec3 v, double far) {
        if (mob.swimming()) mob.swim().drive(v);
        else mob.flight().drive(v, far);
    }

    /** Down on its target, or up to it, so that it is there in so many ticks. {@code lands}: into the ground with all it has, and else it comes out of it level. */
    private static void stoop(CarriedMob mob, Deed.Aim to, int left, int age, double above, boolean lands) {
        Vec3 way = (to.who() == null ? to.at() : to.who().position().add(0, to.who().getBbHeight() * 0.3, 0)).add(0, above, 0).subtract(mob.position());
        double room = to.who() == null ? 0 : (to.who().getBbWidth() + mob.getBbWidth()) * 0.4, far = way.length();
        Vec3 goes = mob.getDeltaMovement();
        if (far - room < 0.3 || past(goes, way, left)) {   // it is there, or was a tick ago: on past them, and slower, not dead still in one tick
            double on = lands ? 0.75 : 0.92;
            drive(mob, goes.multiply(on, 0.4, on), 0);
            return;
        }
        double quick = mob.nimble(0.4), late = 1 / quick - 1, share = (far - room) / far;
        double ticks = Math.max(1, left - (age < late * 3 ? late : 0));                                    // it makes up at once for the ticks in which it gets going
        Vec3 v = new Vec3(way.x * share / ticks, way.y * share / Math.max(1, ticks * LEVELS), way.z * share / ticks);
        v = Steps.noseFirst(v, mob.getYRot());             // who it flew past while it drew itself up is behind it: then it comes down there
        if (v.length() > FASTEST) v = v.normalize().scale(FASTEST);
        double starts = left + age < 12 ? 1 : Math.min(1, (age + 1) / 3.0);                                // not from nothing to a dive in one tick
        Vec3 now = mob.getDeltaMovement().add(v.subtract(mob.getDeltaMovement()).scale(left < 3 ? Math.max(quick, 0.5) : quick * starts));
        if (!lands) now = new Vec3(now.x, Math.max(now.y, sinks(-way.y)), now.z);
        drive(mob, now, way.horizontalDistance());
    }

    /** Whether what it dives at lies behind it now, at the end of the dive. {@code left}: ticks to go. Before that it may have flown past while it drew itself up, and still has to turn. */
    static boolean past(Vec3 goes, Vec3 way, int left) {
        return left < 6 && goes.horizontalDistance() > 0.3 && goes.x * way.x + goes.z * way.z <= 0;
    }

    /** How fast it may still go down that far above where its dive ends, to be level there. */
    static double sinks(double high) {
        return -Math.sqrt(2 * LEVELING * Math.max(0, high)) - 0.05;
    }

    /** Straight up, or down, so that it is that high in time. What it had of speed along the ground runs out. */
    private static void climb(CarriedMob mob, Going g) {
        Vec3 v = mob.getDeltaMovement();
        double quick = mob.nimble(0.4), late = 1 / quick - 1, up = Math.clamp((g.top - mob.getY()) / Math.max(1, g.lasts - g.age - (g.age < late * 3 ? late : 0)), -FASTEST, FASTEST);
        drive(mob, new Vec3(v.x * 0.92, v.y + (up - v.y) * quick, v.z * 0.92), 0);
    }

    private static void dash(CarriedMob mob, Step s, Going g) {
        if (free(mob)) {
            Vec3 v = mob.getDeltaMovement();
            drive(mob, v.add(g.way.scale(s.dash()).subtract(v).scale(mob.nimble(1))), Math.abs(s.dash()) * (g.lasts - g.age));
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

    /** Its enemy, when that is still about as near as where the attack may start, or whom its rider looks at. {@code who}: one of the players instead, or null. */
    private Deed.Aim aim(CarriedMob mob, Step s, LivingEntity who) {
        Vec3 from = origin(mob, s);
        if (s.to().equals("spot") && spot == null) spot = ground(mob);
        Vec3 spot = who == null ? this.spot : spots.computeIfAbsent(who, e -> floor(mob, e.position(), 0.5));
        if (s.moved()) {                                   // so far on and aside, on the ground there; a line stops at the first wall
            Vec3 way = Vec3.directionFromRotation(0, mob.getYRot()), start = s.to().equals("spot") ? spot : mob.position();
            Vec3 at = floor(mob, start.add(way.scale(s.ahead())).add(new Vec3(-way.z, 0, way.x).scale(s.aside())), 2.5);
            return new Deed.Aim(s.line() ? before(mob, from, at.add(0, s.deed().radius(), 0)) : at, new Vec3(0, 1, 0), null);
        }
        if (s.to().equals("self")) return new Deed.Aim(from, mob.getViewVector(1f), mob);
        if (s.to().equals("look")) {
            BlockHitResult seen = looks(mob, s);
            return new Deed.Aim(seen.getLocation(), seen.getType() == HitResult.Type.BLOCK ? Vec3.atLowerCornerOf(seen.getDirection().getUnitVec3i()) : UP, null);
        }
        if (s.to().equals("spot")) return new Deed.Aim(s.line() ? before(mob, from, spot) : spot, new Vec3(0, 1, 0), null);
        LivingEntity t = who != null ? who : target(mob);
        Vec3 view = looker(mob).getViewVector(1f);
        Vec3 to = t != null ? t.getBoundingBox().getCenter() : from.add(view.scale(far));
        BlockHitResult wall = mob.level().clip(new ClipContext(from, to, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        if (wall.getType() == HitResult.Type.BLOCK) return new Deed.Aim(wall.getLocation(), Vec3.atLowerCornerOf(wall.getDirection().getUnitVec3i()), null);
        return new Deed.Aim(to, t == null ? view : to.subtract(from).normalize(), t);
    }

    /** The first block that its locator looks at, no further than it reaches. */
    private BlockHitResult looks(CarriedMob mob, Step s) {
        String by = s.from() != null ? s.from() : at;
        Vec3 from = origin(mob, s), way = by == null ? null : mob.locatorDirection(by);
        if (!Behaviors.finite(way) || way.lengthSqr() < 1e-6) way = mob.getViewVector(1f);
        return mob.level().clip(new ClipContext(from, from.add(way.normalize().scale(far)), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
    }

    private static Deed.Reach reach(CarriedMob mob, Step s, Deed.Aim hand) {
        return s.line() || s.cover() || s.cone() > 0 ? new Deed.Reach(s.line() ? hand.at() : null, s.cover(), ahead(mob), s.cone(), -1) : null;
    }

    /** The way that something in front of it goes: that in which a warning on the ground was drawn. */
    private static Vec3 ahead(CarriedMob mob) {
        return mcforall.runtime.fx.Spots.ahead(UP, mob);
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
        return new Deed.Aim(from, way == null || way.lengthSqr() < 1e-6 ? looker(mob).getViewVector(1f) : way.normalize(), mob, s.from() != null ? s.from() : at);
    }

    private static LivingEntity looker(CarriedMob mob) {
        return mob.rideable() && mob.getFirstPassenger() instanceof LivingEntity rider && mob.rides(rider) ? rider : mob;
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

    /** The ground there, from so much higher down. Who flies looks further down than who stands. */
    private static Vec3 floor(CarriedMob mob, Vec3 at, double up) {
        BlockHitResult floor = mob.level().clip(new ClipContext(at.add(0, up, 0), at.add(0, mob.flight() != null && mob.flight().airborne() ? -48 : -12, 0), ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, mob));
        return floor.getType() == HitResult.Type.BLOCK ? floor.getLocation() : at;
    }
}
