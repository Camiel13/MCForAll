package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.rig.Rig;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

/**
 * Part of what a creature does, made from one entry of {@code behavior} in its definition. A project can add its own
 * with {@link Behaviors#register}; Python then names it with {@code behavior.java("my_mod:charge", ...)}.
 * Behaviors only exist on the server.
 */
public interface Behavior {
    /** Add goals with {@code mob.goal(...)} and {@code mob.targetGoal(...)}. Called once, while the creature is made. */
    default void attach(CarriedMob mob) {}

    /** Every server tick. */
    default void tick(CarriedMob mob) {}

    /** A clip passed a mark, such as "hit". */
    default void mark(CarriedMob mob, Rig.Clip clip, String name) {}

    default void save(ValueOutput out) {}

    default void load(ValueInput in) {}
}
