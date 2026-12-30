package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.Life;
import mcforall.runtime.fx.Bodies;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.RigidBody;
import mcforall.runtime.fx.Solver;
import mcforall.runtime.fx.Sounds;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaterniond;
import org.joml.Quaternionf;
import org.joml.Vector3d;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.function.DoubleConsumer;
import java.util.function.DoubleSupplier;

/**
 * Physics instead of a will of its own: a creature that falls, bounces, rolls and lies still. With a shape it is a
 * {@link RigidBody} that turns freely, together with all others; without one it stands upright, and only its clips make it look as if it rolls.
 */
public final class Body implements Behavior, Bodies.Mover {
    private static final int LEAVES_THROWER = 10;        // ticks in which it cannot hit whoever threw it
    private static final double SOMEBODY = 0.65, QUIET = 1.2; // as heavy as a player, in blocks of water; a softer touch is not heard
    // A blow with the hand: its force, as weight times blocks per second; no faster than this; and what would go slower than that stays where it is
    private static final double BLOW = 0.75, FASTEST = 4.5, STAYS = 0.75, REACH = 8;
    private static final double SEEN = 64;               // blocks away that a player can look at who it goes to
    private static final double FLIES = 0.2;             // blocks per tick: what goes slower than that is not in its flight, and is not sent back

    /** The numbers that can change while the game runs, with the names that they have in Python. */
    public static final List<String> SETTINGS = List.of("bounce", "friction", "gravity", "density", "drag", "knockback");

    private final RigidBody rigid;                       // or null
    private final Setting[] settings;
    private double bounce, friction, gravity, density, drag, knockback;
    private final boolean pushed, returns;
    private final double hitSpeed;
    private final int life;
    private final Identifier onHit;
    private final SoundEvent knock;
    private final float hurt;
    private final Vec3 hook, axis;                       // where it hangs and the line that it turns around, in its own space, from its middle; or null
    private final double spring, damping;
    private final double seeks;                          // degrees per tick that it bends towards whom it was thrown at
    private final CarriedMob mob;
    private Entity prey;                                 // whom, or null: also when it went by
    private boolean slept;
    private Entity thrower;
    private int age;
    private Vec3 left = Vec3.ZERO, was;                  // its movement and place as this code left them
    private Quaternionf saved;
    private Vec3 hangs;
    private float rest;                                  // the way it looked when it was hung up
    private int knocked, around;                         // when it was last heard, and what lay around it when it fell asleep

    private record Setting(double low, double high, DoubleSupplier now, DoubleConsumer change) {}

    Body(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        bounce = Behaviors.clampFinite(p.number("bounce", 0.2), 0.2, 0, 0.95);
        friction = Behaviors.clampFinite(p.number("friction", 0.6), 0.6, 0, 1);
        gravity = Behaviors.clampFinite(p.number("gravity", 22), 22, 0, 200) / 400;
        density = Behaviors.clampFinite(p.number("density", 2.5), 2.5, 0.05, 20);
        drag = Behaviors.clampFinite(p.number("drag", 0.05), 0.05, 0, 20);
        settings = new Setting[]{new Setting(0, 0.95, () -> bounce, v -> bounce = v), new Setting(0, 1, () -> friction, v -> friction = v),
                new Setting(0, 200, () -> gravity * 400, v -> gravity = v / 400), new Setting(0.05, 20, () -> density, v -> density = v),
                new Setting(0, 20, () -> drag, v -> drag = v), new Setting(0, 20, () -> knockback, v -> knockback = v)};
        knockback = Behaviors.clampFinite(p.number("knockback", 1), 1, 0, 20);
        pushed = p.flag("pushed", false);
        returns = p.flag("returns", false);
        seeks = Behaviors.clampFinite(p.number("seeks", 0), 0, 0, 720) / 20;
        hitSpeed = Behaviors.clampFinite(p.number("hit_speed", 5), 5, 0, 200) / 20;
        life = (int) Math.round(Behaviors.clampFinite(p.number("life", 20), 20, 0, 86400) * 20);
        String effect = p.text("on_hit", null), shape = p.text("shape", null);
        onHit = effect == null ? null : Identifier.parse(effect);
        double w = mob.definition().width(), h = mob.definition().height();
        rigid = shape == null ? null : shape.equals("ball") ? RigidBody.ball(Math.min(w, h)) : boxes(p, w, h);
        knock = Life.sound(p.json().get("knock"));
        hurt = (float) Behaviors.clampFinite(p.number("hurt", 0), 0, 0, 1000);
        hook = point(p, "hook");
        axis = point(p, "axis");
        spring = Behaviors.clampFinite(p.number("spring", 0), 0, 0, 10);
        damping = Behaviors.clampFinite(p.number("damping", 0.15), 0.15, 0, 5);
        passOn();
        mob.body(this);
    }

    private static Vec3 point(Behaviors.Params p, String name) {
        return p.json().get(name) instanceof JsonArray a ? new Vec3(a.get(0).getAsDouble(), a.get(1).getAsDouble(), a.get(2).getAsDouble()) : null;
    }

    /** The boxes that were given, or one as large as the hitbox. */
    private static RigidBody boxes(Behaviors.Params p, double w, double h) {
        if (!(p.json().get("boxes") instanceof JsonArray all)) return RigidBody.box(w, h, w);
        List<RigidBody.Shape> shapes = new ArrayList<>();
        for (JsonElement e : all) {
            double[] v = e.getAsJsonArray().asList().stream().mapToDouble(JsonElement::getAsDouble).toArray();
            shapes.add(new RigidBody.Shape(v[0], v[1], v[2], v[3], v[4], v[5]));
        }
        return RigidBody.of(shapes);
    }

    private void passOn() {
        if (rigid == null) return;
        rigid.bounce = bounce;
        rigid.friction = friction;
        rigid.gravity = gravity * 400;
        rigid.density = density;
        rigid.drag = drag;
        rigid.wake();
    }

    /** Change a setting of this one while the game runs. False when there is no such setting. */
    public boolean set(String name, double value) {
        int i = SETTINGS.indexOf(name);
        if (i < 0) return false;
        settings[i].change().accept(Math.clamp(value, settings[i].low(), settings[i].high()));
        passOn();
        return true;
    }

    /** Its settings as the arguments of {@code behavior.body(...)}. */
    public String describe() {
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < settings.length; i++) {
            String v = String.format(Locale.ROOT, "%.3f", settings[i].now().getAsDouble()).replaceAll("0+$", "").replaceAll("\\.$", "");
            out.append(i > 0 ? ", " : "").append(SETTINGS.get(i)).append('=').append(v);
        }
        return out.toString();
    }

    public double gravity() {
        return gravity;
    }

    /** What turns freely, or null when it only stands upright. */
    @Override
    public RigidBody rigid() {
        return rigid;
    }

    public void thrownBy(Entity e) {
        thrower = e;
        if (seeks <= 0) return;
        mcforall.runtime.Deed.Aim seen = e instanceof net.minecraft.world.entity.player.Player p ? mcforall.runtime.Deed.look(p, SEEN) : null;
        prey = seen != null ? seen.who() : e instanceof net.minecraft.world.entity.Mob m ? m.getTarget() : null;
    }

    /** It bends towards them until it went by: who steps aside at the right moment is rid of it. */
    private Vec3 seek(Vec3 v) {
        double fast = v.length();
        if (prey == null || fast < FLIES) return v;
        Vec3 to = prey.getBoundingBox().getCenter().subtract(mob.getBoundingBox().getCenter());
        if (!prey.isAlive() || prey.isRemoved() || prey.level() != mob.level() || age > 3 && to.dot(v) < 0) {
            prey = null;
            return v;
        }
        if (to.lengthSqr() < 1e-4) return v;
        Vec3 now = Steps.bend(v.scale(1 / fast), to.normalize(), seeks).scale(fast), more = now.subtract(v).scale(20);
        mob.setDeltaMovement(now);
        if (rigid != null && was != null) {
            rigid.strike(new Vector3d(more.x, more.y, more.z), new Vector3d());
            left = now;
        }
        return now;
    }

    @Override
    public void tick(CarriedMob mob) {
        if (age == 0 && mob.level() instanceof ServerLevel level && life > 0) Bodies.add(level, mob);
        if (life > 0 && ++age > life) mob.discard();
        else if (life == 0) age = 1;
    }

    /** Instead of walking. */
    public void travel(CarriedMob mob) {
        if (mob.isRemoved() || !(mob.level() instanceof ServerLevel level)) return;
        if (!Behaviors.finite(mob.getDeltaMovement())) mob.setDeltaMovement(Vec3.ZERO);
        Vec3 v = seek(mob.getDeltaMovement());
        if (onHit != null && v.length() >= hitSpeed) {
            Entity met = meets(mob, v);
            if (met != null) {
                burst(mob, level, mob.position().add(v.scale(0.5)), v);
                return;
            }
        }
        if (rigid != null) {
            turnFreely(mob, level, v);
            return;
        }
        boolean wet = mob.isInWater();
        Bodies.Step step = Bodies.step(mob, wet ? gravity * 0.25 : gravity, bounce, friction, wet ? 0.9 : Math.exp(-drag / 20));
        if (onHit != null && step.speed() >= hitSpeed) {
            burst(mob, level, mob.position(), Vec3.ZERO);
            return;
        }
        if (step.speed() > gravity * 3) mob.needsSync = true;
        if (step.speed() > 0.05) mob.hit(step.speed() * 20);
        Vec3 now = left = mob.getDeltaMovement();
        if (now.horizontalDistanceSqr() > 1e-4) {      // it rolls the way it goes
            float yaw = (float) Math.toDegrees(Math.atan2(-now.x, now.z));
            mob.setYRot(yaw);
            mob.setYBodyRot(yaw);
            mob.setYHeadRot(yaw);
        }
    }

    /** What happened to it since the last tick goes to its body, which moves at the end of this tick with all others. */
    private void turnFreely(CarriedMob mob, ServerLevel level, Vec3 v) {
        double half = mob.getBbHeight() / 2;
        if (was == null) {
            if (hangs == null) rest = mob.getYRot();
            Quaterniond upright = new Quaterniond().rotationY(-Math.toRadians(rest));
            rigid.turn.set(upright);
            if (hook != null) {
                Vector3d own = new Vector3d(hook.x, hook.y, hook.z).add(rigid.origin);
                rigid.put(mob.getX(), mob.getY() + half, mob.getZ());
                Vector3d at = hangs == null ? rigid.place(own) : new Vector3d(hangs.x, hangs.y, hangs.z);
                hangs = new Vec3(at.x, at.y, at.z);
                rigid.hook = new RigidBody.Hook(own, at, axis == null ? null : upright.transform(new Vector3d(axis.x, axis.y, axis.z)).normalize(), spring, damping, upright);
            }
            if (saved != null) rigid.turn.set(saved);
            rigid.put(mob.getX(), mob.getY() + half, mob.getZ());
            rigid.velocity.set(v.x * 20, v.y * 20, v.z * 20);
            if (thrower != null) rigid.spin.set(v.z, 0, -v.x).mul(12);   // whatever is thrown turns
        } else {
            // Whatever else moved it: a teleport, a piston, a blow, somebody who walks into it
            Vec3 place = mob.position().subtract(was);
            if (place.lengthSqr() > 1e-8) {
                rigid.at.add(place.x, place.y, place.z);
                if (rigid.hook != null && place.lengthSqr() > 1) {
                    rigid.hook.at().add(place.x, place.y, place.z);
                    hangs = hangs.add(place);
                }
                rigid.wake();
            }
            Vec3 more = v.subtract(left);
            if (more.lengthSqr() > 4e-5) rigid.push(new Vector3d(more.x, more.y, more.z).mul(20), new Vector3d(0, rigid.hy * 0.4, 0));
        }
        if (pushed) walkedInto(level);
        if (rigid.asleep() && (mob.tickCount + mob.getId()) % 20 == 0 && around != around(level)) rigid.wake();
        Bodies.join(level, this);
    }

    /** The blocks and the water around it, as one number. */
    private int around(ServerLevel level) {
        double r = rigid.radius() + 0.1;
        Solver.World world = Bodies.world(level);
        return 31 * world.solid(new AABB(rigid.at.x - r, rigid.at.y - r, rigid.at.z - r, rigid.at.x + r, rigid.at.y + r, rigid.at.z + r)).hashCode()
                + Objects.hashCode(world.fluid(rigid.at.x, rigid.at.y - r, rigid.at.y + r, rigid.at.z));
    }

    @Override
    public void moved(ServerLevel level) {
        if (mob.isRemoved()) return;
        Vector3d middle = rigid.place(rigid.origin);
        mob.setPos(middle.x, middle.y - mob.getBbHeight() / 2, middle.z);
        mob.takeAlong(level);
        mob.setOnGround(rigid.touching());
        mob.setYRot(0);
        mob.setYBodyRot(0);
        mob.setYHeadRot(0);
        boolean still = rigid.asleep(), sleeps = still && slept;
        if (still && !slept) around = around(level);
        slept = still;
        if (!sleeps) {
            mob.turned(new Quaternionf(rigid.turn), still);
            mob.needsSync = true;                      // in every tick, or it stutters for Bedrock players
        }
        left = new Vec3(rigid.velocity.x, rigid.velocity.y, rigid.velocity.z).scale(0.05);
        mob.setDeltaMovement(left);
        was = mob.position();
        double hit = rigid.hit();
        if (slept) return;
        if (hurt > 0) hit = Math.max(hit, runOver(level));
        if (knock != null && hit > QUIET && mob.tickCount - knocked > 2 && Bodies.mayKnock(level)) {
            knocked = mob.tickCount;
            double size = Math.cbrt(rigid.mass() / rigid.density);
            Sounds.play(level, knock, mob.position(), SoundSource.NEUTRAL, (float) Math.clamp(hit * 0.1, 0.1, 1), (float) Math.clamp(1.4 - 0.45 * size, 0.55, 1.4), p -> true);
        }
        if (hit > 1) mob.hit(hit);
        if (onHit != null && hit >= hitSpeed * 20 && !mob.isRemoved()) burst(mob, level, mob.position(), Vec3.ZERO);
    }

    @Override
    public boolean still() {
        return slept;
    }

    @Override
    public Entity shown() {
        return mob;
    }

    /**
     * For what hangs: where its feet would be when it hung straight down and looked at yaw 0, or null. That place never changes. The game tells clients this one, because Bedrock goes to a new
     * place and to a new turn at different speeds: a long chain would leave its hook. So there it only turns, around that hook. A Java player with the mod gets the real places from us.
     */
    public Vec3 anchor() {
        return hangs == null || hook == null ? null : hangs.subtract(hook.x, hook.y + mob.getBbHeight() / 2, hook.z);
    }

    /** Tell everybody how it lies, also when it does not move: somebody new sees it. */
    public void tellAgain() {
        if (rigid != null) rigid.wake();
    }

    /** Whether clients have to hear where it is. */
    public boolean moves() {
        return rigid != null && was != null && !slept;
    }

    /**
     * Somebody hits it, or an arrow does. That gives what a hand can give to something of its weight, at the place where it is hit: a crate slides and tips over, a lamp swings, a rock
     * does not care.
     */
    public void struck(DamageSource source) {
        Entity by = source.getDirectEntity();
        if (by == null || by == mob || source.is(net.minecraft.tags.DamageTypeTags.IS_EXPLOSION) || !(mob.level() instanceof ServerLevel level)) return;
        if (knock != null && Bodies.mayKnock(level)) Sounds.play(level, knock, mob.position(), SoundSource.NEUTRAL, 0.5f, 1.1f, p -> true);
        if (returns && source.getEntity() instanceof LivingEntity e && e != thrower && left.length() > FLIES) {
            back(e);
            return;
        }
        boolean hand = by instanceof LivingEntity;
        Vec3 look = hand ? by.getViewVector(1f) : by.getDeltaMovement().normalize(), from = hand ? by.getEyePosition() : by.position().subtract(look);
        Vec3 way = new Vec3(look.x, Math.max(0.1, look.y * 0.5), look.z).normalize();
        double mass = rigid != null ? rigid.mass() : density * mob.getBbWidth() * mob.getBbWidth() * mob.getBbHeight();
        double fast = Math.min(FASTEST, BLOW * knockback * (!hand ? 0.5 : by.isSprinting() ? 1.6 : 1) / mass);
        if (fast < STAYS) return;
        if (rigid == null || was == null) mob.setDeltaMovement(mob.getDeltaMovement().add(way.scale(fast / 20)));
        else rigid.strike(new Vector3d(way.x, way.y, way.z).mul(fast), rigid.meets(new Vector3d(from.x, from.y, from.z), new Vector3d(look.x, look.y, look.z), REACH));
    }

    /** As fast as it came, the way that this one looks. It is theirs now. */
    private void back(LivingEntity e) {
        Vec3 to = e.getViewVector(1f).scale(left.length());
        if (rigid == null || was == null) mob.setDeltaMovement(to);
        else rigid.strike(new Vector3d(to.x, to.y, to.z).mul(20).sub(rigid.velocity), new Vector3d());
        prey = seeks > 0 ? thrower : null;
        thrower = e;
        age = 1;                                           // it just left their hand
    }

    // ---- for Collide ----

    /** Who threw it, or null. */
    LivingEntity thrower() {
        return thrower instanceof LivingEntity l && !l.isRemoved() ? l : null;
    }

    /** Whether it only just left the hand of this one. */
    boolean leaves(Entity e) {
        return e == thrower && age < LEAVES_THROWER;
    }

    boolean hangs() {
        return rigid != null && rigid.hook != null;
    }

    /** Blocks per tick that no part of it exceeds. */
    double fastest() {
        return slept ? 0 : (rigid.velocity.length() + rigid.spin.length() * rigid.radius()) / 20;
    }

    /** How far what hangs goes in a tick at the place where it is nearest to this box: the end of a beam goes faster than its middle. */
    Vec3 speedAt(AABB b) {
        Vector3d r = new Vector3d(Math.clamp(rigid.at.x, b.minX, b.maxX), Math.clamp(rigid.at.y, b.minY, b.maxY), Math.clamp(rigid.at.z, b.minZ, b.maxZ)).sub(rigid.at);
        if (r.length() > rigid.radius()) r.normalize(rigid.radius());
        Vector3d v = new Vector3d(rigid.spin).cross(r).add(rigid.velocity);
        return new Vec3(v.x, v.y, v.z).scale(0.05);
    }

    /** The room that it takes, however it is turned. */
    AABB around() {
        if (rigid == null) return mob.getBoundingBox();
        double r = rigid.radius();
        return new AABB(rigid.at.x - r, rigid.at.y - r, rigid.at.z - r, rigid.at.x + r, rigid.at.y + r, rigid.at.z + r);
    }

    /** Whether its real shape touches this box somewhere on a way that ends {@code ahead} of where it is now. */
    boolean sweeps(AABB box, Vec3 way, Vec3 ahead) {
        if (rigid == null) return true;
        int steps = Math.clamp((int) Math.ceil(way.length() / 0.3), 1, 16);
        for (int i = 0; i <= steps; i++) if (rigid.in(box.move(way.scale(1 - (double) i / steps).subtract(ahead)), 0.05)) return true;
        return false;
    }

    /** What is left of its speed after it ran into somebody, and how much of it they get: a pebble bounces off, a rock goes on. */
    double share() {
        double mass = rigid != null ? rigid.mass() : density * mob.getBbWidth() * mob.getBbWidth() * mob.getBbHeight();
        return mass / (mass + SOMEBODY);
    }

    void slow(double share) {
        mob.setDeltaMovement(mob.getDeltaMovement().scale(share));
        if (rigid == null) return;
        rigid.velocity.mul(share);
        left = mob.getDeltaMovement();
    }

    /** Whoever walks into it takes it along, as far as they are strong enough. */
    private void walkedInto(ServerLevel level) {
        for (LivingEntity e : level.getEntitiesOfClass(LivingEntity.class, mob.getBoundingBox().inflate(0.4), e -> e != mob && e.isAlive() && !e.isSpectator())) {
            Vec3 went = e.getKnownMovement().scale(20);
            if (e instanceof CarriedMob m && !m.definition().alive() || went.horizontalDistanceSqr() < 0.5 || !rigid.in(e.getBoundingBox(), 0.1)) continue;
            Vector3d way = new Vector3d(rigid.at.x - e.getX(), 0, rigid.at.z - e.getZ());
            if (way.lengthSquared() < 1e-6) continue;
            double lacks = way.normalize().dot(went.x, 0, went.z) * 1.1 - way.dot(rigid.velocity);
            if (lacks > 0.05) rigid.strike(way.mul(lacks * SOMEBODY / (SOMEBODY + rigid.mass())), new Vector3d(0, Math.clamp(e.getY() + 0.3 - rigid.at.y, -rigid.hy, rigid.hy), 0));
        }
    }

    /** Whoever is in its way gets hurt and thrown aside, and it loses some of its speed. Returns how fast that was. */
    private double runOver(ServerLevel level) {
        double speed = rigid.velocity.length(), most = 0, r = rigid.radius();
        if (speed < hitSpeed * 20) return 0;
        AABB near = new AABB(rigid.at.x - r, rigid.at.y - r, rigid.at.z - r, rigid.at.x + r, rigid.at.y + r, rigid.at.z + r);
        for (LivingEntity e : level.getEntitiesOfClass(LivingEntity.class, near, e -> e != mob && e.isAlive() && !e.isSpectator())) {
            if (e == thrower && age < LEAVES_THROWER || e instanceof CarriedMob m && (m.body() != null || m.definition().scenery()) || !rigid.in(e.getBoundingBox(), 0.1)) continue;
            Vec3 v = new Vec3(rigid.velocity.x, rigid.velocity.y, rigid.velocity.z);
            if (v.dot(e.getBoundingBox().getCenter().subtract(rigid.at.x, rigid.at.y, rigid.at.z)) <= 0) continue;     // it already went by
            LivingEntity by = thrower instanceof LivingEntity l && !l.isRemoved() ? l : mob;
            if (!e.hurtServer(level, level.damageSources().mobAttack(by), (float) (hurt * Math.min(2, speed / Math.max(1, hitSpeed * 20))))) continue;
            double share = rigid.mass() / (rigid.mass() + SOMEBODY);
            e.push(v.x * 0.05 * share, 0.15 + Math.max(0, v.y * 0.05) * share, v.z * 0.05 * share);
            e.hurtMarked = true;
            rigid.velocity.mul(share);
            most = Math.max(most, speed);
        }
        left = new Vec3(rigid.velocity.x, rigid.velocity.y, rigid.velocity.z).scale(0.05);
        mob.setDeltaMovement(left);
        return most;
    }

    private Entity meets(CarriedMob mob, Vec3 v) {
        AABB way = mob.getBoundingBox().expandTowards(v);
        for (LivingEntity e : mob.level().getEntitiesOfClass(LivingEntity.class, way.inflate(0.1), e -> e != mob && e.isAlive() && !e.isSpectator())) {
            if (e == thrower && age < LEAVES_THROWER || e instanceof CarriedMob m && (m.body() != null || m.definition().scenery())) continue;
            return e;
        }
        return null;
    }

    /** {@code ahead}: how much further it would have gone in this tick, into whoever is there. */
    private void burst(CarriedMob mob, ServerLevel level, Vec3 at, Vec3 ahead) {
        for (Collide c : mob.behaviors(Collide.class)) c.last(mob, level, ahead);
        mob.discard();
        Entity source = thrower != null && !thrower.isRemoved() ? thrower : null;
        Effects.play(level, onHit, at.add(0, mob.getBbHeight() * 0.3, 0), new Vec3(0, 1, 0), 1f, source);
    }

    @Override
    public void save(ValueOutput out) {
        out.putInt("mcforall_age", age);
        if (hangs == null) return;
        out.putDouble("mcforall_hangs_x", hangs.x);
        out.putDouble("mcforall_hangs_y", hangs.y);
        out.putDouble("mcforall_hangs_z", hangs.z);
        out.putFloat("mcforall_hangs_to", rest);
    }

    @Override
    public void load(ValueInput in) {
        age = in.getIntOr("mcforall_age", age);
        double x = in.getDoubleOr("mcforall_hangs_x", Double.NaN);
        if (Double.isNaN(x)) return;
        hangs = new Vec3(x, in.getDoubleOr("mcforall_hangs_y", 0), in.getDoubleOr("mcforall_hangs_z", 0));
        rest = in.getFloatOr("mcforall_hangs_to", 0);
    }

    /** How it lay when the world was saved. */
    public void lay(Quaternionf turn) {
        saved = turn;
    }
}
