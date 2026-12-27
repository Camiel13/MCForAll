package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerBossEvent;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.BossEvent;

import java.util.List;
import java.util.Locale;

/** A bar with its name and health, at the top of the screen of everyone within {@code within} blocks. */
final class Boss implements Behavior {
    private static final int EVERY = 5;

    private final double within;
    private final String when;
    private final BossEvent.BossBarColor color;
    private final BossEvent.BossBarOverlay parts;
    private ServerBossEvent bar;
    private boolean gone;

    Boss(CarriedMob mob, Behaviors.Params p) {
        within = Behaviors.clampFinite(p.number("within", 40), 40, 4, 128);
        when = p.text("when", null);
        color = BossEvent.BossBarColor.valueOf(p.text("color", "purple").toUpperCase(Locale.ROOT));
        int n = (int) p.number("parts", 1);
        parts = n <= 1 ? BossEvent.BossBarOverlay.PROGRESS : BossEvent.BossBarOverlay.valueOf("NOTCHED_" + n);
    }

    @Override
    public void tick(CarriedMob mob) {
        if (gone || mob.tickCount % EVERY != 0 || !(mob.level() instanceof ServerLevel level)) return;
        if (bar == null) {
            //? if >=26.1
            bar = new ServerBossEvent(java.util.UUID.randomUUID(), mob.getDisplayName(), color, parts);
            //? else
            //~ bar = new ServerBossEvent(mob.getDisplayName(), color, parts);
            //? end
        }
        bar.setName(mob.getDisplayName());
        bar.setProgress(Math.clamp(mob.getHealth() / mob.getMaxHealth(), 0f, 1f));
        boolean shown = !mob.isDeadOrDying() && mob.holds(when);
        for (ServerPlayer p : level.players()) if (shown && p.distanceToSqr(mob) < within * within) bar.addPlayer(p);
        for (ServerPlayer p : List.copyOf(bar.getPlayers())) {
            if (!shown || p.level() != level || p.hasDisconnected() || p.distanceToSqr(mob) > (within + 8) * (within + 8)) bar.removePlayer(p);
        }
    }

    @Override
    public void removed(CarriedMob mob) {
        gone = true;                                       // in the tick in which it goes, the others in its list may still have their turn
        if (bar != null) bar.removeAllPlayers();
    }
}
