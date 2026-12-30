package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Deed;
import mcforall.runtime.Life;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.Sounds;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.boss.enderdragon.EndCrystal;
import net.minecraft.world.phys.Vec3;

import java.util.Comparator;

/**
 * It draws strength from something near: a crystal, a totem, an altar, a creature that heals it. The nearest one gives it health, with a ray from there to it, and when that one is broken it feels it. A crystal of the End
 * shows the beam that it has in the game.
 */
final class Feed implements Behavior {
    private static final int LOOKS = 5;

    private final Names.Kinds on;
    private final double within;
    private final float heal, loses;
    private final int every;
    private final String when, clip;
    private final boolean breaks;                          // its clip ends what it was busy with
    private final Identifier ray, effect;
    private final SoundEvent sound;
    private Entity from;
    private int left;

    Feed(CarriedMob mob, Behaviors.Params p) {
        on = Names.kinds(p.json(), "on");
        within = Behaviors.clampFinite(p.number("within", 32), 32, 1, 128);
        heal = (float) Behaviors.clampFinite(p.number("heal", 1), 1, 0, 1000);
        loses = (float) Behaviors.clampFinite(p.number("loses", 0), 0, 0, 1000);
        every = (int) Math.max(1, Math.round(Behaviors.clampFinite(p.number("every", 1), 1, 0.05, 600) * 20));
        when = p.text("when", null);
        clip = p.text("clip", null);
        breaks = p.flag("breaks", true);
        ray = Deed.id(p.json(), "ray");
        effect = Deed.id(p.json(), "effect");
        sound = Life.sound(p.json().get("sound"));
    }

    @Override
    public void tick(CarriedMob mob) {
        if (!(mob.level() instanceof ServerLevel level)) return;
        if (from != null && from.isRemoved()) {
            boolean broken = from.getRemovalReason() == null || from.getRemovalReason().shouldDestroy();
            from = null;
            if (broken && !mob.isDeadOrDying()) breaks(mob, level);
        }
        if ((mob.tickCount + mob.getId()) % LOOKS == 0) turn(mob.isDeadOrDying() || !mob.holds(when) ? null : nearest(mob));
        if (from == null) return;
        if (from instanceof EndCrystal c) c.setBeamTarget(mob.blockPosition());
        if (--left > 0) return;
        left = every;
        if (heal > 0 && mob.getHealth() < mob.getMaxHealth()) mob.heal(heal);
        EffectDefinition d = ray == null ? null : Effects.get(ray);
        if (d != null) Effects.aim(level, d, from.getBoundingBox().getCenter(), mob.getBoundingBox().getCenter(), 1f, mob, null);
    }

    private void turn(Entity to) {
        if (to != from && from instanceof EndCrystal c) c.setBeamTarget(null);
        if (to != from) left = 0;
        from = to;
    }

    private Entity nearest(CarriedMob mob) {
        return mob.level().getEntities(mob, mob.getBoundingBox().inflate(within), e -> e.isAlive() && on.has(e) && e.distanceToSqr(mob) <= within * within).stream()
                .min(Comparator.comparingDouble(e -> e.distanceToSqr(mob))).orElse(null);
    }

    /** What fed it is gone. It does not die of that. */
    private void breaks(CarriedMob mob, ServerLevel level) {
        if (loses > 0) mob.setHealth(Math.max(1, mob.getHealth() - loses));
        Vec3 middle = mob.getBoundingBox().getCenter();
        if (effect != null) Effects.play(level, effect, middle, new Vec3(0, 1, 0), 1f, mob);
        if (sound != null) Sounds.play(level, sound, middle, SoundSource.HOSTILE, 1f, 1f, p -> true);
        if (clip != null && (breaks || mob.action() == null)) mob.play(clip);
    }

    @Override
    public void removed(CarriedMob mob) {
        turn(null);
    }
}
