package mcforall.runtime.mixin;

import mcforall.runtime.Enchants;
import mcforall.runtime.OwnItems;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.Enchantment;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Which enchantments an item of ours takes. To the game all of them are potatoes. */
@Mixin(Enchantment.class)
abstract class EnchantmentMixin {
    @Inject(method = {"canEnchant", "isSupportedItem"}, at = @At("HEAD"), cancellable = true)
    private void mcforall$fits(ItemStack stack, CallbackInfoReturnable<Boolean> info) {
        OwnItems.Kind k = OwnItems.kind(stack);
        if (k != null) info.setReturnValue(Enchants.fits((Enchantment) (Object) this, k, false));
    }

    @Inject(method = "isPrimaryItem", at = @At("HEAD"), cancellable = true)
    private void mcforall$first(ItemStack stack, CallbackInfoReturnable<Boolean> info) {
        OwnItems.Kind k = OwnItems.kind(stack);
        if (k != null) info.setReturnValue(Enchants.fits((Enchantment) (Object) this, k, true));
    }
}
