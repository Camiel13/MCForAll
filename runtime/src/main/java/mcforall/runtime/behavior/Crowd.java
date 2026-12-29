package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.player.Player;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * For a group of players: with every one more a blow takes off less, as if it had more health, and each of them has a pause of their own between two blows. The game counts about two blows per second
 * on one creature, from everybody together, so without that five players hit hardly harder than two.
 */
public final class Crowd implements Behavior {
    private static final int EVERY = 20;

    /** The last blow of a player that counted: until which tick only a harder one counts, and how hard it was. */
    public record Blow(int until, float amount) {}

    private final double more, within;
    private final int stays;                               // ticks that who left still counts
    private final Map<UUID, Integer> seen = new HashMap<>();
    private final Map<UUID, Blow> blows = new HashMap<>();

    Crowd(CarriedMob mob, Behaviors.Params p) {
        more = Behaviors.clampFinite(p.number("more", 0.75), 0.75, 0, 10);
        within = Behaviors.clampFinite(p.number("within", 48), 48, 4, 256);
        stays = (int) Math.round(Behaviors.clampFinite(p.number("stays", 120), 120, 0, 3600) * 20);
        mob.crowd(this);
    }

    /** How many times as strong it is with so many players. */
    static double strength(double more, int players) {
        return 1 + more * Math.max(0, players - 1);
    }

    /** How many times as strong it is now. */
    public double strength() {
        return strength(more, seen.size());
    }

    /** How many take part. */
    public int players() {
        return seen.size();
    }

    @Override
    public void tick(CarriedMob mob) {
        if (mob.tickCount % EVERY != 1) return;
        for (Player p : mob.level().players()) if (takesPart(p) && p.distanceToSqr(mob) < within * within) seen.put(p.getUUID(), mob.tickCount);
        seen.values().removeIf(last -> mob.tickCount - last > stays);
        blows.values().removeIf(b -> b.until < mob.tickCount);
    }

    private static boolean takesPart(Player p) {
        return p.isAlive() && !p.isSpectator() && !p.isCreative();
    }

    /** The last blow of this player that still counts, or null. */
    public Blow last(Player by) {
        return blows.get(by.getUUID());
    }

    public void struck(CarriedMob mob, Player by, Blow blow) {
        if (takesPart(by)) seen.put(by.getUUID(), mob.tickCount);
        blows.put(by.getUUID(), blow);
    }
}
