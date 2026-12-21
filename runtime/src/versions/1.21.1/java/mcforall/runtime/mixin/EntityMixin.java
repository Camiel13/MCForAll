package mcforall.runtime.mixin;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.fx.BedrockRubble;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Newer versions tell an entity by themselves that it leaves the world. */
@Mixin(Entity.class)
abstract class EntityMixin {
    @Inject(method = "setRemoved", at = @At("TAIL"))
    private void mcforall$removed(Entity.RemovalReason reason, CallbackInfo info) {
        if ((Object) this instanceof CarriedMob mob) mob.onRemoval(reason);
        else if ((Object) this instanceof BedrockRubble rubble) rubble.onRemoval(reason);
    }
}
