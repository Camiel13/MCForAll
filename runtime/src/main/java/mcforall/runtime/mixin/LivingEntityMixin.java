package mcforall.runtime.mixin;

import mcforall.runtime.Statuses;
import net.minecraft.world.entity.LivingEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** What takes away all effects of the game, such as milk, takes away ours. */
@Mixin(LivingEntity.class)
abstract class LivingEntityMixin {
    @Inject(method = "removeAllEffects", at = @At("RETURN"), cancellable = true)
    private void mcforall$cleared(CallbackInfoReturnable<Boolean> info) {
        LivingEntity me = (LivingEntity) (Object) this;
        if (!me.level().isClientSide() && Statuses.clear(me)) info.setReturnValue(true);
    }
}
