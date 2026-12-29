package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Deed;
import mcforall.runtime.Life;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.Sounds;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.phys.Vec3;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Whoever keeps hitting it gets less and less out of that. Each of them has a row of their own: blows that come so soon after one another belong to it, and those beyond the first few count for a share.
 * The row ends when they leave it alone for a moment.
 */
public final class Toughen implements Behavior {
    private record Row(int blows, int last) {}

    private final Map<UUID, Row> rows = new HashMap<>();
    private final int after, within;
    private final double to;
    private final String flag, when;
    private final Identifier effect;
    private final SoundEvent sound;
    private int until;                                     // the tick up to which its flag is on

    Toughen(CarriedMob mob, Behaviors.Params p) {
        after = (int) Behaviors.clampFinite(p.number("after", 4), 4, 1, 100);
        within = (int) Math.max(1, Math.round(Behaviors.clampFinite(p.number("within", 1.5), 1.5, 0.1, 60) * 20));
        to = Behaviors.clampFinite(p.number("to", 0.25), 0.25, 0, 1);
        flag = p.text("flag", null);
        when = p.text("when", null);
        effect = Deed.id(p.json(), "effect");
        sound = Life.sound(p.json().get("sound"));
        mob.tough(this);
    }

    /** What the next blow of whoever this comes from counts for. */
    public double share(CarriedMob mob, DamageSource source) {
        return source.getEntity() instanceof LivingEntity by && hard(mob, by) ? to : 1;
    }

    private boolean hard(CarriedMob mob, LivingEntity by) {
        Row r = rows.get(by.getUUID());
        return r != null && r.blows >= after && mob.tickCount - r.last <= within && mob.holds(when);
    }

    @Override
    public void hurt(CarriedMob mob, DamageSource source, float amount) {
        if (!(source.getEntity() instanceof LivingEntity by) || by == mob || !(mob.level() instanceof ServerLevel level)) return;
        boolean hard = hard(mob, by);
        Row r = rows.get(by.getUUID());
        if (r != null && r.last == mob.tickCount) return;                                    // one blow that comes twice
        rows.put(by.getUUID(), new Row(r == null || mob.tickCount - r.last > within ? 1 : r.blows + 1, mob.tickCount));
        if (flag != null && hard(mob, by)) {
            until = mob.tickCount + within;
            mob.setFlag(flag, true);
        }
        if (!hard) return;
        Vec3 at = source.getSourcePosition() != null && source.getDirectEntity() != by ? source.getSourcePosition() : struck(mob, by);
        if (effect != null) Effects.play(level, effect, at, by.getEyePosition().subtract(at).normalize(), 1f, mob);
        if (sound != null) Sounds.play(level, sound, at, SoundSource.HOSTILE, 1f, 0.95f + level.getRandom().nextFloat() * 0.1f, p -> true);
    }

    /** Where a blow of this one lands: the first thing of its body that they look at, or else the side that is nearest to them. */
    private static Vec3 struck(CarriedMob mob, LivingEntity by) {
        Deed.Aim seen = Deed.look(by, 8);
        if (seen != null && seen.who() == mob) return seen.at();
        Vec3 eyes = by.getEyePosition();
        var box = mob.getBoundingBox();
        return new Vec3(Math.clamp(eyes.x, box.minX, box.maxX), Math.clamp(eyes.y, box.minY, box.maxY), Math.clamp(eyes.z, box.minZ, box.maxZ));
    }

    @Override
    public void tick(CarriedMob mob) {
        if (until > 0 && mob.tickCount > until) {
            until = 0;
            mob.setFlag(flag, false);
        }
        if (mob.tickCount % 200 == 0) rows.values().removeIf(r -> mob.tickCount - r.last > within);
    }
}
