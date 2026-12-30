package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import mcforall.runtime.CarriedMob;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerBossEvent;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.BossEvent;

import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** A bar at the top of the screen of everybody near, with a number of the creature: crystals that are left, how far its shield is, how angry it is. Everybody has one of their own, in their own language. */
final class Bar implements Behavior {
    private static final int EVERY = 5;

    private final JsonElement text;
    private final String value, most, when;
    private final double within;
    private final BossEvent.BossBarColor color;
    private final BossEvent.BossBarOverlay parts;
    private final Map<ServerPlayer, ServerBossEvent> bars = new HashMap<>();
    private boolean gone;

    Bar(CarriedMob mob, Behaviors.Params p) {
        text = p.json().get("text");
        value = p.text("value", "");
        most = p.text("most", "100");
        when = p.text("when", null);
        within = Behaviors.clampFinite(p.number("within", 40), 40, 4, 256);
        color = BossEvent.BossBarColor.valueOf(p.text("color", "white").toUpperCase(Locale.ROOT));
        int n = (int) p.number("parts", 1);
        parts = n <= 1 ? BossEvent.BossBarOverlay.PROGRESS : BossEvent.BossBarOverlay.valueOf("NOTCHED_" + n);
    }

    @Override
    public void tick(CarriedMob mob) {
        if (gone || mob.tickCount % EVERY != 0 || !(mob.level() instanceof ServerLevel level)) return;
        for (ServerPlayer p : level.players()) if (sees(mob, level, p, within)) show(mob, p);
        for (ServerPlayer p : List.copyOf(bars.keySet())) if (!sees(mob, level, p, within + 8)) bars.remove(p).removeAllPlayers();
    }

    private boolean sees(CarriedMob mob, ServerLevel level, ServerPlayer p, double far) {
        return !mob.isDeadOrDying() && p.level() == level && !p.isRemoved() && !p.hasDisconnected() && p.distanceToSqr(mob) < far * far && mob.holds(when, p);
    }

    private void show(CarriedMob mob, ServerPlayer p) {
        Component said = Words.of(text, p, name -> mob.number(name, p));
        ServerBossEvent bar = bars.computeIfAbsent(p, who -> {
            //? if >=26.1
            return new ServerBossEvent(java.util.UUID.randomUUID(), said, color, parts);
            //? else
            //~ return new ServerBossEvent(said, color, parts);
            //? end
        });
        double full = Character.isDigit(most.charAt(0)) ? Integer.parseInt(most) : mob.number(most, p);
        bar.setName(said);
        bar.setProgress(full <= 0 ? 0f : (float) Math.clamp(mob.number(value, p) / full, 0.0, 1.0));
        bar.addPlayer(p);
    }

    @Override
    public void removed(CarriedMob mob) {
        gone = true;                                       // in the tick in which it goes, the others in its list may still have their turn
        bars.values().forEach(ServerBossEvent::removeAllPlayers);
        bars.clear();
    }
}
