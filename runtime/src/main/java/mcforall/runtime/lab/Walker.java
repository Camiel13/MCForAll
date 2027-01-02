package mcforall.runtime.lab;

import com.mojang.authlib.GameProfile;
import net.fabricmc.fabric.api.entity.FakePlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.RandomSource;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.phys.Vec3;

import java.util.UUID;

/**
 * A player who is not there: it walks, stands still, circles around somebody and runs off again, the same every time with the same seed. Creatures see it as any other player, and it
 * counts what hits it. Blows take as much of its health as of anybody in such armor; when it dies, that is written down, and it goes on with full health.
 */
final class Walker extends FakePlayer {
    static final String NAME = "Walker";
    private static final double WALK = 4.3 / 20, SPRINT = 5.6 / 20, SWIM = 2.6 / 20;
    private static final int STRIKES = 25;               // ticks from one blow to the next
    private static final int HEALS = 80;                 // ticks for half a heart, as for somebody who ate

    private enum Way { STAND, WALK, CIRCLE, RUN }

    private final RandomSource dice;
    private final int radius;
    private final boolean armed;                          // it hits back
    private final Way only;                               // all that it does, or null for a mix
    private final LivingEntity other;                           // whom it walks around
    private Way way = Way.STAND;
    private Vec3 to, home;                                // home: where it first stood, for when it falls out of the world
    private int left = 40, blocked, side = 1;
    private double near = 4;
    int hits;
    float damage;

    /** {@code number}: which of them it is, from 0. */
    Walker(ServerLevel level, LivingEntity other, Watch.Scene scene, int number) {
        super(level, profile(number == 0 ? NAME : NAME + (number + 1)));
        this.other = other;
        radius = scene.radius();
        armed = scene.armed();
        only = switch (scene.way()) {
            case "stand" -> Way.STAND;
            case "circle" -> Way.CIRCLE;
            case "run" -> Way.RUN;
            default -> null;
        };
        dice = RandomSource.create(scene.seed() + 7919L * number);
        getAttribute(Attributes.ARMOR).setBaseValue(scene.armor());
        getAttribute(Attributes.ARMOR_TOUGHNESS).setBaseValue(scene.tough());
    }

    private static GameProfile profile(String name) {
        return new GameProfile(UUID.nameUUIDFromBytes(name.getBytes()), name);
    }

    private void choose() {
        double what = dice.nextDouble();
        way = only != null ? only : what < 0.2 ? Way.STAND : what < 0.55 ? Way.WALK : what < 0.8 ? Way.CIRCLE : Way.RUN;
        left = way == Way.STAND ? 40 + dice.nextInt(60) : way == Way.CIRCLE ? 60 + dice.nextInt(60) : 240;
        side = dice.nextBoolean() ? 1 : -1;
        near = 2.5 + other.getBbWidth() / 2 + dice.nextDouble() * 3;
        double a = dice.nextDouble() * Math.PI * 2, r = Math.sqrt(dice.nextDouble()) * radius * 0.8;
        if (way == Way.RUN) {                             // to the other side of the middle than where it is
            Vec3 from = other.position();
            a = Math.atan2(-from.z, -from.x) + (dice.nextDouble() - 0.5);
            r = radius * 0.75;
        }
        to = new Vec3(Math.cos(a) * r, getY() + (dice.nextDouble() - 0.5) * 6, Math.sin(a) * r);
    }

    /** Of a player the game knows only what their own game says, and nobody plays this one: without this it would seem to stand still for whoever aims ahead of it. */
    @Override
    public Vec3 getKnownMovement() {
        return getDeltaMovement();
    }

    @Override
    public void tick() {
        if (home == null && onGround()) home = position();
        if (home != null && getY() < home.y - 60) {
            setPos(home);
            setDeltaMovement(Vec3.ZERO);
            choose();
        }
        if (--left <= 0 || to != null && (way == Way.WALK || way == Way.RUN) && to.subtract(position()).horizontalDistance() < 0.8) choose();
        boolean wet = !level().getFluidState(BlockPos.containing(getX(), getY() + 0.9, getZ())).isEmpty();
        Vec3 want = Vec3.ZERO;
        if (way == Way.CIRCLE) {
            Vec3 from = position().subtract(other.position()).multiply(1, 0, 1);
            double d = Math.max(0.1, from.length());
            Vec3 out = from.scale(1 / d);
            want = new Vec3(-out.z * side, 0, out.x * side).add(out.scale(Math.clamp((near - d) * 0.6, -1.5, 1))).normalize();
            if (position().horizontalDistance() > radius * 0.9) way = Way.STAND;
        } else if (way != Way.STAND && to != null) {
            want = to.subtract(position()).multiply(1, wet ? 1 : 0, 1).normalize();
        }
        want = want.scale(wet ? SWIM : way == Way.RUN ? SPRINT : WALK);
        Vec3 v = getDeltaMovement();
        double grip = wet ? 0.2 : onGround() ? 0.4 : 0.08, down = wet ? v.y + (want.y - v.y) * 0.2 : (v.y - 0.08) * 0.98;
        if (!wet && horizontalCollision && onGround() && want.lengthSqr() > 0) {
            down = 0.42;
            if (++blocked > 6) {                           // a wall: somewhere else then
                blocked = 0;
                choose();
            }
        }
        v = new Vec3(v.x + (want.x - v.x) * grip, down, v.z + (want.z - v.z) * grip);
        setDeltaMovement(v);
        move(MoverType.SELF, v);
        if (onGround() && getDeltaMovement().y < 0) setDeltaMovement(getDeltaMovement().multiply(1, 0, 1));
        resetFallDistance();
        // On its way somewhere it looks where it goes, and else at them
        Vec3 look = (way == Way.WALK || way == Way.RUN) && to != null ? to.subtract(position()) : other.position().subtract(position());
        float yaw = (float) Math.toDegrees(Math.atan2(-look.x, look.z));
        setYRot(yaw);
        setYHeadRot(yaw);
        setYBodyRot(yaw);
        pause(pause() - 1);
        tickEffects();
        if (getHealth() <= 0) setHealth(getMaxHealth());
        else if (tickCount % HEALS == 0) heal(1);
        if (isInLava()) clearFire();
        if (armed && tickCount % STRIKES == 0 && other.isAlive() && other.getHealth() > other.getMaxHealth() * 0.1 && distanceTo(other) < 3.5 + other.getBbWidth() / 2 && level() instanceof ServerLevel level) {
            other.hurtServer(level, damageSources().playerAttack(this), other.getMaxHealth() / 20);
        }
    }

    @Override
    //? if >=1.21.3
    public boolean isInvulnerableTo(ServerLevel level, DamageSource source) {
    //? else
    //~ public boolean isInvulnerableTo(DamageSource source) {
    //? end
        return false;
    }

    @Override
    public boolean hurtServer(ServerLevel level, DamageSource source, float amount) {
        if (source.getEntity() == null && isInLava() || source.getEntity() == this) return false;      // that is no blow of a creature
        float had = getHealth();
        boolean came = super.hurtServer(level, source, amount);
        if (!came) return false;
        hits++;
        damage += amount;
        if (getHealth() <= 0) Watch.hurt(this, source, amount, had);
        return true;
    }

    /** It goes on, and drops nothing. */
    @Override
    public void die(DamageSource source) {
        Watch.died(this, source);
    }

    /** Ticks in which the game does not let another blow through. */
    private int pause() {
        //? if >=26.3
        //~ return getInvulnerableTime();
        //? else
        return invulnerableTime;
        //? end
    }

    private void pause(int ticks) {
        //? if >=26.3
        //~ setInvulnerableTime(Math.max(0, ticks));
        //? else
        invulnerableTime = Math.max(0, ticks);
        //? end
    }
}
