package mcforall.runtime.mixin;

import mcforall.runtime.OwnItems;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Where our items go on a body. Later versions of the game read that from the item. */
@Mixin(LivingEntity.class)
abstract class WornMixin {
    @Inject(method = "getEquipmentSlotForItem", at = @At("HEAD"), cancellable = true)
    private void mcforall$worn(ItemStack stack, CallbackInfoReturnable<EquipmentSlot> info) {
        OwnItems.Kind k = OwnItems.kind(stack);
        if (k != null && k.wear() != null) info.setReturnValue(k.wear());
    }
}
