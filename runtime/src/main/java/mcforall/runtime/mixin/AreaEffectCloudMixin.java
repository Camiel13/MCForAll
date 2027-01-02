package mcforall.runtime.mixin;

import mcforall.runtime.Guests;
import net.minecraft.world.entity.AreaEffectCloud;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** What Bedrock players see of a cloud on the ground, see {@link Guests#cloud}. */
@Mixin(AreaEffectCloud.class)
abstract class AreaEffectCloudMixin {
    @Inject(method = "tick", at = @At("HEAD"))
    private void mcforall$puffs(CallbackInfo info) {
        Guests.cloud((AreaEffectCloud) (Object) this);
    }
}
