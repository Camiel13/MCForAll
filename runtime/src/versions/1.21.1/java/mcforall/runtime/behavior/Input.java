package mcforall.runtime.behavior;

import mcforall.runtime.mixin.LivingEntityAccessor;
import net.minecraft.world.entity.player.Player;

/** Which keys a rider holds. This version only tells the server where a rider goes and about jump, so sprint is what the game itself allows. */
public record Input(boolean forward, boolean backward, boolean jump, boolean sprint) {
    static Input of(Player rider) {
        return new Input(rider.zza > 0.01f, rider.zza < -0.01f, ((LivingEntityAccessor) rider).mcforall$jumping(), rider.isSprinting());
    }
}
