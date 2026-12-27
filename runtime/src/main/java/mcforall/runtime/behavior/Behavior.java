package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.rig.Rig;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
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

    /** A player uses what is in their hand on it, which may be nothing. True when that did something: then the others are not asked. */
    default boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        return false;
    }

    /** It lost health, and lives. */
    default void hurt(CarriedMob mob, DamageSource source, float amount) {}

    /** A blow takes its last health. True when it does not die of that: then the others are not asked. */
    default boolean dying(CarriedMob mob, DamageSource source) {
        return false;
    }

    /** It hit something, this fast in blocks per second: a body a block, another body or who stood in its way, and what has {@link Collide} whoever it ran into. */
    default void hit(CarriedMob mob, double speed) {}

    /** It killed someone. */
    default void killed(CarriedMob mob, LivingEntity victim) {}

    /** It leaves the world: dead, taken away, or stored with the land that it stands on. */
    default void removed(CarriedMob mob) {}

    default void save(ValueOutput out) {}

    default void load(ValueInput in) {}
}
