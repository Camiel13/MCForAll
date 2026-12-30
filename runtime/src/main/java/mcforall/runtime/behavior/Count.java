package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;

/** Keeps a number at how many of something there are around the place where it belongs: crystals that are left, guards that still stand, prisoners. */
final class Count implements Behavior {
    private static final int EVERY = 10;                   // ticks

    private final Names.Kinds on;
    private final String number, key, when;
    private final double within;
    private Vec3 middle;                                   // where it came into the world
    private int now = -1;

    Count(CarriedMob mob, Behaviors.Params p) {
        on = Names.kinds(p.json(), "on");
        number = p.text("number", "count");
        key = "mcforall_count_" + number;
        within = Behaviors.clampFinite(p.number("within", 48), 48, 1, 128);
        when = p.text("when", null);
    }

    @Override
    public void tick(CarriedMob mob) {
        if (middle == null) middle = mob.position();
        if ((mob.tickCount + mob.getId()) % EVERY != 0 && now >= 0 || mob.isDeadOrDying() || !mob.holds(when)) return;
        Vec3 at = mob.home() != null && mob.home().place() != null ? mob.home().place() : middle;
        now = mob.level().getEntities(mob, new AABB(at, at).inflate(within), e -> e.isAlive() && on.has(e) && near(e, at)).size();
        if (mob.number(number, null) != now) mob.number(number, now, null);
    }

    private boolean near(Entity e, Vec3 at) {
        return e.position().distanceToSqr(at) <= within * within;
    }

    @Override
    public void save(ValueOutput out) {
        if (middle != null) out.putString(key, middle.x + "," + middle.y + "," + middle.z);
    }

    @Override
    public void load(ValueInput in) {
        String[] at = in.getStringOr(key, "").split(",");
        try {
            if (at.length == 3) middle = new Vec3(Double.parseDouble(at[0]), Double.parseDouble(at[1]), Double.parseDouble(at[2]));
        } catch (NumberFormatException e) {
            middle = null;                                 // the place where it is now, then
        }
    }
}
