package mcforall.runtime.behavior;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.List;

/**
 * A place where it belongs: where it came into the world, until somebody gives it another. It strays no further than {@code within} blocks, gives up
 * an enemy that is more than {@code chase} blocks from there, and comes back. With {@code patrol}, places seen from home, it walks past those in turn,
 * waiting {@code pause} seconds at each.
 */
public final class Home implements Behavior {
    private static final String KEY = "mcforall_home";
    private static final int GIVE_UP = 20 * 30;            // ticks on the way to one place of its round

    private final CarriedMob mob;
    private final double within, chase, speed;
    private final int pause;
    private final List<Vec3> patrol = new ArrayList<>();
    private final String when;
    private Vec3 place;
    private int next;
    private boolean told;                                  // the game knows how far it may stray

    Home(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        within = Behaviors.clampFinite(p.number("within", 16), 16, 1, 128);
        chase = Behaviors.clampFinite(p.number("chase", within * 2), within * 2, 1, 256);
        speed = Behaviors.clampFinite(p.number("speed", 1), 1, 0.1, 5);
        pause = (int) Math.round(Behaviors.clampFinite(p.number("pause", 3), 3, 0, 3600) * 20);
        when = p.text("when", null);
        if (p.json().get("patrol") instanceof JsonArray all) {
            for (JsonElement e : all) {
                JsonArray at = e.getAsJsonArray();
                patrol.add(new Vec3(at.get(0).getAsDouble(), at.get(1).getAsDouble(), at.get(2).getAsDouble()));
            }
        }
        mob.home(this);
    }

    /** Where it belongs now, or null while it goes where it likes. */
    public Vec3 place() {
        return mob.holds(when) ? place : null;
    }

    public void place(Vec3 at) {
        if (!Behaviors.finite(at)) return;
        place = at;
        next = 0;
        told = false;
    }

    /** How far it strays by itself. */
    public double within() {
        return within;
    }

    /** Whether this enemy is near enough to its home to fight. */
    public boolean minds(LivingEntity enemy) {
        Vec3 home = place();
        return home == null || enemy.position().distanceToSqr(home) <= chase * chase;
    }

    @Override
    public void tick(CarriedMob mob) {
        if (place == null) place(mob.position());
        boolean here = place() != null;
        if (here != told) {
            mob.setHomeTo(BlockPos.containing(place), here ? Mth.ceil(within) : -1);
            told = here;
        }
        if (here && mob.getTarget() != null && !minds(mob.getTarget())) mob.setTarget(null);
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.goal(3, new Back());
        if (!patrol.isEmpty()) mob.goal(4, new Round());
    }

    private boolean free() {
        return !mob.busy() && place() != null;
    }

    private double away(Vec3 from) {
        return Math.hypot(mob.getX() - from.x, mob.getZ() - from.z);
    }

    /** Comes back when something took it too far away. */
    private final class Back extends Goal {
        private int path;

        Back() {
            setFlags(EnumSet.of(Flag.MOVE));
        }

        @Override
        public boolean canUse() {
            return free() && away(place) > within + 2 + reach();
        }

        @Override
        public boolean canContinueToUse() {
            return free() && away(place) > Math.max(1.5, within / 2);
        }

        @Override
        public void start() {
            path = 0;
        }

        @Override
        public void tick() {
            if (--path > 0) return;
            path = 10;
            mob.head(place, speed);
        }

        @Override
        public void stop() {
            mob.halt();
        }
    }

    private double reach() {                               // a round may lead further away than it strays
        return patrol.stream().mapToDouble(p -> Math.max(0, p.horizontalDistance() - within)).max().orElse(0);
    }

    /** Past the places of its round, again and again. */
    private final class Round extends Goal {
        private int wait, path, left;

        Round() {
            setFlags(EnumSet.of(Flag.MOVE));
        }

        private Vec3 to() {
            Vec3 to = place.add(patrol.get(next % patrol.size()));
            if (mob.flight() != null && mob.flight().airborne() || mob.swimming()) return to;
            BlockPos column = BlockPos.containing(to);     // the ground there, when that is near what was asked: a round goes over hills
            if (!mob.level().hasChunkAt(column)) return to;
            int y = mob.level().getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, column.getX(), column.getZ());
            return Math.abs(y - to.y) <= 6 ? new Vec3(to.x, y, to.z) : to;
        }

        @Override
        public boolean canUse() {
            return free() && (mob.flight() == null || mob.flight().state() == Flight.State.GROUND || mob.flight().state() == Flight.State.AIR);
        }

        @Override
        public void start() {
            path = 0;
            left = GIVE_UP;
        }

        @Override
        public void stop() {
            mob.halt();
        }

        @Override
        public boolean requiresUpdateEveryTick() {
            return true;
        }

        @Override
        public void tick() {
            if (wait > 0) {
                wait--;
                return;
            }
            Vec3 to = to();
            if (away(to) < 1 + mob.getBbWidth() / 2 || --left <= 0) {
                next = (next + 1) % patrol.size();
                wait = pause;
                path = 0;
                left = GIVE_UP;
                if (pause > 0) mob.halt();
            } else if (--path <= 0) {
                path = 20;
                if (mob.flight() != null && mob.flight().airborne()) mob.flight().goTo(to, 0.7, 0);
                else mob.head(to, speed);
            }
        }
    }

    @Override
    public void save(ValueOutput out) {
        if (place != null) out.putString(KEY, place.x + " " + place.y + " " + place.z + " " + next);
    }

    @Override
    public void load(ValueInput in) {
        String[] at = in.getStringOr(KEY, "").split(" ");
        if (at.length != 4) return;
        try {
            place(new Vec3(Double.parseDouble(at[0]), Double.parseDouble(at[1]), Double.parseDouble(at[2])));
            next = Math.max(0, Integer.parseInt(at[3]));
        } catch (NumberFormatException e) {
            mcforall.runtime.McForAll.LOGGER.warn("[MCForAll] Ignoring a home that is no place: '{}'", String.join(" ", at));
        }
    }
}
