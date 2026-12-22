package mcforall.runtime.mixin;

import mcforall.runtime.OwnItems;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Tells when somebody has eaten an item of ours. */
@Mixin(ItemStack.class)
abstract class ItemStackMixin {
    @Inject(method = "finishUsingItem", at = @At("HEAD"))
    private void mcforall$eaten(Level level, LivingEntity who, CallbackInfoReturnable<ItemStack> info) {
        if (!level.isClientSide()) OwnItems.eaten((ItemStack) (Object) this, who);
    }
}
