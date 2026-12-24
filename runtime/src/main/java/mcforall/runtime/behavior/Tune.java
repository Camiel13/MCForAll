package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Music;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;

/** Music for everyone within {@code within} blocks, while it has an enemy or all the time. */
final class Tune implements Behavior {
    private static final int EVERY = 5;

    private final Identifier name;
    private final double within;
    private final boolean fight;
    private final String when;

    Tune(CarriedMob mob, Behaviors.Params p) {
        name = Identifier.parse(p.text("name", ""));
        within = Behaviors.clampFinite(p.number("within", 40), 40, 1, 256);
        fight = p.flag("fight", true);
        when = p.text("when", null);
    }

    @Override
    public void tick(CarriedMob mob) {
        if (mob.tickCount % EVERY != 0 || !(mob.level() instanceof ServerLevel level) || mob.isDeadOrDying() || fight && mob.getTarget() == null || !mob.holds(when)) return;
        for (ServerPlayer p : level.players()) if (p.distanceToSqr(mob) < within * within) Music.near(p, name);
    }
}
