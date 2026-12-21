package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Player;

import java.util.EnumSet;

/** Comes to a player who holds one of {@code item}, and looks at it. */
final class Lure implements Behavior {
    private static final double SEES = 10, CLOSE = 2.5;

    private final Names.Items item;
    private final double speed;
    private final String when;

    Lure(CarriedMob mob, Behaviors.Params p) {
        item = Names.items(p.json(), "item");
        speed = Behaviors.clampFinite(p.number("speed", 1.2), 1.2, 0.1, 5);
        when = p.text("when", null);
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.goal(3, new Goal() {
            private Player player;

            {
                setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
            }

            @Override
            public boolean canUse() {
                if (mob.busy() || !mob.holds(when) || mob.flight() != null && mob.flight().airborne()) return false;
                player = null;
                double best = SEES * SEES;
                for (Player p : mob.level().players()) {
                    double d = p.distanceToSqr(mob);
                    if (d < best && !p.isSpectator() && (item.has(p.getMainHandItem()) || item.has(p.getOffhandItem()))) {
                        best = d;
                        player = p;
                    }
                }
                return player != null;
            }

            @Override
            public void tick() {
                mob.getLookControl().setLookAt(player, 30, 30);
                if (player.distanceToSqr(mob) < CLOSE * CLOSE + mob.getBbWidth() * mob.getBbWidth() / 4) mob.getNavigation().stop();
                else mob.getNavigation().moveTo(player, speed);
            }

            @Override
            public void stop() {
                mob.getNavigation().stop();
            }
        });
    }
}
