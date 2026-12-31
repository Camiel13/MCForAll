package mcforall.runtime.client;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Held;
import mcforall.runtime.McForAll;
import net.minecraft.world.entity.boss.enderdragon.EndCrystal;
import net.minecraft.world.phys.Vec3;

/** The beam of a crystal ends in the creature that it feeds, as that is drawn at this moment. The game goes from block to block, ahead of what somebody sees. */
public final class Beams {
    private static final double LOW = 2;                   // blocks that the game draws both ends higher than it is told

    private Beams() {}

    /** Whether what it feeds is gone through a gate: then there is nothing for its beam to end in. */
    public static boolean lost(EndCrystal crystal, float partial) {
        Held to = crystal.getBeamTarget() == null ? null : crystal.getAttached(McForAll.FEEDS);
        return to != null && crystal.level().getEntity(to.who()) instanceof CarriedMob mob && mob.gone(mob.shown(to.at().isEmpty() ? null : to.at(), partial));
    }

    /** From the crystal to where its beam has to end, as the game wants to hear it, or null to leave it to the game. */
    public static Vec3 way(EndCrystal crystal, float partial) {
        Held to = crystal.getBeamTarget() == null ? null : crystal.getAttached(McForAll.FEEDS);
        if (to == null || !(crystal.level().getEntity(to.who()) instanceof CarriedMob mob) || mob.isRemoved()) return null;
        return mob.shown(to.at().isEmpty() ? null : to.at(), partial).subtract(crystal.getPosition(partial)).subtract(0, LOW, 0);
    }
}
