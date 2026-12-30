package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.tags.DamageTypeTags;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/** How hard everything lands that comes from it, whatever somebody wears: its blows, what it throws, its blasts and its breath. {@code LivingEntityMixin} asks for it when the game has counted armor and enchantments. */
public final class Might implements Behavior {
    /** Ticks after a blow in which a fall comes from it. */
    private static final int FALLS = 100;
    private final double pierce, most;
    private final long within;
    private final Map<UUID, Deque<Taken>> lately = new HashMap<>();

    private record Taken(long tick, float much) {}

    Might(CarriedMob mob, Behaviors.Params p) {
        pierce = Behaviors.clampFinite(p.number("pierce", 0), 0, 0, 1);
        most = Behaviors.clampFinite(p.number("most", 0), 0, 0, 1);
        within = Math.round(Behaviors.clampFinite(p.number("within", 0), 0, 0, 60) * 20);
        mob.might(this);
    }

    /** That of whoever this comes from, or null. */
    public static Might of(DamageSource source) {
        return source.getEntity() instanceof CarriedMob m ? m.might() : null;
    }

    /** What gets through something that lets {@code left} of {@code blow} through for others. What stops all of a blow still does. */
    public float through(float blow, float left) {
        return left <= 0 || left >= blow ? left : (float) (left + (blow - left) * pierce);
    }

    /** That of whoever just hit somebody who now comes down hard, or null: the fall belongs to the blow. */
    public static Might threw(DamageSource source, LivingEntity victim) {
        return source.is(DamageTypeTags.IS_FALL) && victim.getLastHurtByMob() instanceof CarriedMob m && victim.tickCount - victim.getLastHurtByMobTimestamp() < FALLS ? m.might() : null;
    }

    /** No more than this share of all the health that a player can have, together with what it took from them in the last moments. */
    public float atMost(LivingEntity victim, float blow, boolean falls) {
        if (most <= 0 || !(victim instanceof Player)) return blow;
        long now = victim.level().getGameTime(), counts = falls ? FALLS : within;
        lately.values().removeIf(d -> d.isEmpty() || now - d.getLast().tick >= Math.max(within, FALLS));
        Deque<Taken> before = lately.computeIfAbsent(victim.getUUID(), k -> new ArrayDeque<>());
        float left = (float) (victim.getMaxHealth() * most);
        for (Taken t : before) if (now - t.tick < counts) left -= t.much;
        float lands = Math.clamp(blow, 0, Math.max(0, left));
        if (lands > 0) before.add(new Taken(now, lands));
        if (before.size() > 200) before.removeFirst();
        return lands;
    }
}
