package mcforall.runtime.mixin;

import mcforall.runtime.OwnBlocks;
import mcforall.runtime.OwnItems;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Tells when somebody has eaten an item of ours, and puts down those that are blocks. */
@Mixin(ItemStack.class)
abstract class ItemStackMixin {
    @Inject(method = "finishUsingItem", at = @At("HEAD"))
    private void mcforall$eaten(Level level, LivingEntity who, CallbackInfoReturnable<ItemStack> info) {
        if (!level.isClientSide()) OwnItems.eaten((ItemStack) (Object) this, who);
    }

    @Inject(method = "useOn", at = @At("HEAD"), cancellable = true)
    private void mcforall$place(UseOnContext at, CallbackInfoReturnable<InteractionResult> info) {
        InteractionResult done = OwnBlocks.place((ItemStack) (Object) this, at);
        if (done != null) info.setReturnValue(done);
    }
}
