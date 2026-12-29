package mcforall.runtime.mixin;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.OwnItems;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Lets bows of the game find arrows of ours, and who is held does not get off by sneaking. */
@Mixin(Player.class)
abstract class PlayerMixin {
    @Inject(method = "getProjectile", at = @At("HEAD"), cancellable = true)
    private void mcforall$arrow(ItemStack weapon, CallbackInfoReturnable<ItemStack> info) {
        ItemStack own = OwnItems.arrow((Player) (Object) this, weapon);
        if (own != null) info.setReturnValue(own);
    }

    @Inject(method = "wantsToStopRiding", at = @At("HEAD"), cancellable = true)
    private void mcforall$held(CallbackInfoReturnable<Boolean> info) {
        if (((Player) (Object) this).getVehicle() instanceof CarriedMob m && m.held() == (Object) this) info.setReturnValue(false);
    }
}
