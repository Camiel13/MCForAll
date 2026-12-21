package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.fx.Bodies;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.RigidBody;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaternionf;
import org.joml.Vector3d;

import java.util.List;
import java.util.Locale;
import java.util.function.DoubleConsumer;
import java.util.function.DoubleSupplier;

/**
 * Physics instead of a will of its own: a creature that falls, bounces, rolls and lies still. With a shape it is a
 * {@link RigidBody} that turns freely; without one it stands upright, and only its clips make it look as if it rolls.
 */
public final class Body implements Behavior {
    private static final int LEAVES_THROWER = 10;        // ticks in which it cannot hit whoever threw it

    /** The numbers that can change while the game runs, with the names that they have in Python. */
    public static final List<String> SETTINGS = List.of("bounce", "friction", "gravity", "density", "drag");

    private final RigidBody rigid;                       // or null
    private final Setting[] settings;
    private double bounce, friction, gravity, density, drag;
    private final double hitSpeed;
    private final int life;
    private final Identifier onHit;
    private Entity thrower;
    private int age;
    private Vec3 left = Vec3.ZERO, was;                  // its movement and place as this code left them
    private Quaternionf saved;

    private record Setting(double low, double high, DoubleSupplier now, DoubleConsumer change) {}

    Body(CarriedMob mob, Behaviors.Params p) {
        bounce = Behaviors.clampFinite(p.number("bounce", 0.2), 0.2, 0, 0.95);
        friction = Behaviors.clampFinite(p.number("friction", 0.6), 0.6, 0, 1);
        gravity = Behaviors.clampFinite(p.number("gravity", 22), 22, 0, 200) / 400;
        density = Behaviors.clampFinite(p.number("density", 2.5), 2.5, 0.05, 20);
        drag = Behaviors.clampFinite(p.number("drag", 0.05), 0.05, 0, 20);
        settings = new Setting[]{new Setting(0, 0.95, () -> bounce, v -> bounce = v), new Setting(0, 1, () -> friction, v -> friction = v),
                new Setting(0, 200, () -> gravity * 400, v -> gravity = v / 400), new Setting(0.05, 20, () -> density, v -> density = v),
                new Setting(0, 20, () -> drag, v -> drag = v)};
        hitSpeed = Behaviors.clampFinite(p.number("hit_speed", 5), 5, 0, 200) / 20;
        life = (int) Math.round(Behaviors.clampFinite(p.number("life", 20), 20, 0, 86400) * 20);
        String effect = p.text("on_hit", null), shape = p.text("shape", null);
        onHit = effect == null ? null : Identifier.parse(effect);
        double w = mob.definition().width(), h = mob.definition().height();
        rigid = shape == null ? null : shape.equals("ball") ? RigidBody.ball(Math.min(w, h)) : RigidBody.box(w, h, w);
        passOn();
        mob.body(this);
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
    public RigidBody rigid() {
        return rigid;
    }

    public void thrownBy(Entity e) {
        thrower = e;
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
        Vec3 v = mob.getDeltaMovement();
        if (onHit != null && v.length() >= hitSpeed) {
            Entity met = meets(mob, v);
            if (met != null) {
                burst(mob, level, mob.position().add(v.scale(0.5)));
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
            burst(mob, level, mob.position());
            return;
        }
        if (step.speed() > gravity * 3) mob.needsSync = true;
        Vec3 now = mob.getDeltaMovement();
        if (now.horizontalDistanceSqr() > 1e-4) {      // it rolls the way it goes
            float yaw = (float) Math.toDegrees(Math.atan2(-now.x, now.z));
            mob.setYRot(yaw);
            mob.setYBodyRot(yaw);
            mob.setYHeadRot(yaw);
        }
    }

    private void turnFreely(CarriedMob mob, ServerLevel level, Vec3 v) {
        double half = mob.getBbHeight() / 2;
        if (was == null) {
            if (saved != null) rigid.turn.set(saved);
            else rigid.turn.rotationY(-Math.toRadians(mob.getYRot()));
            rigid.velocity.set(v.x * 20, v.y * 20, v.z * 20);
            rigid.at.set(mob.getX(), mob.getY() + half, mob.getZ());
            if (thrower != null) rigid.spin.set(v.z, 0, -v.x).mul(12);   // whatever is thrown turns
        } else {
            // Whatever else moved it: a teleport, a piston, a blow, somebody who walks into it
            Vec3 place = mob.position().subtract(was);
            if (place.lengthSqr() > 1e-8) {
                rigid.at.add(place.x, place.y, place.z);
                rigid.wake();
            }
            Vec3 more = v.subtract(left);
            if (more.lengthSqr() > 4e-5) rigid.push(new Vector3d(more.x, more.y, more.z).mul(20), new Vector3d(0, rigid.hy * 0.4, 0));
        }
        if (rigid.asleep() && (mob.tickCount + mob.getId()) % 20 == 0 && Bodies.solid(level, mob, mob.getBoundingBox().inflate(0.06)).isEmpty()) rigid.wake();
        boolean slept = rigid.asleep();
        rigid.tick(0.05, mob.isInWater(), area -> Bodies.solid(level, mob, area));
        mob.setPos(rigid.at.x, rigid.at.y - half, rigid.at.z);
        mob.setOnGround(rigid.touching());
        mob.setYRot(0);
        mob.setYBodyRot(0);
        mob.setYHeadRot(0);
        if (!slept) mob.turned(new Quaternionf(rigid.turn));
        left = new Vec3(rigid.velocity.x, rigid.velocity.y, rigid.velocity.z).scale(0.05);
        mob.setDeltaMovement(left);
        was = mob.position();
        if (rigid.hit() > 2) mob.needsSync = true;
        if (onHit != null && rigid.hit() >= hitSpeed * 20) burst(mob, level, mob.position());
    }

    private Entity meets(CarriedMob mob, Vec3 v) {
        AABB way = mob.getBoundingBox().expandTowards(v);
        for (LivingEntity e : mob.level().getEntitiesOfClass(LivingEntity.class, way.inflate(0.1), e -> e != mob && e.isAlive() && !e.isSpectator())) {
            if (e == thrower && age < LEAVES_THROWER || e instanceof CarriedMob m && (m.body() != null || m.definition().scenery())) continue;
            return e;
        }
        return null;
    }

    private void burst(CarriedMob mob, ServerLevel level, Vec3 at) {
        mob.discard();
        Entity source = thrower != null && !thrower.isRemoved() ? thrower : null;
        Effects.play(level, onHit, at.add(0, mob.getBbHeight() * 0.3, 0), new Vec3(0, 1, 0), 1f, source);
    }

    @Override
    public void save(ValueOutput out) {
        out.putInt("mcforall_age", age);
    }

    @Override
    public void load(ValueInput in) {
        age = in.getIntOr("mcforall_age", age);
    }

    /** How it lay when the world was saved. */
    public void lay(Quaternionf turn) {
        saved = turn;
    }
}
