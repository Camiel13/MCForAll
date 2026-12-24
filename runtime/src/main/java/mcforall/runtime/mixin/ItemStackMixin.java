package mcforall.runtime.mixin;

import mcforall.runtime.OwnBlocks;
import mcforall.runtime.OwnItems;
import mcforall.runtime.Rules;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.UseOnContext;
import net.minecraft.world.level.Level;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Tells when somebody has eaten an item of ours, holds its button or lets it go, or made any, and puts down those that are blocks. */
@Mixin(ItemStack.class)
abstract class ItemStackMixin {
    @Inject(method = "finishUsingItem", at = @At("HEAD"))
    private void mcforall$eaten(Level level, LivingEntity who, CallbackInfoReturnable<ItemStack> info) {
        if (!level.isClientSide()) OwnItems.eaten((ItemStack) (Object) this, who);
    }

    @Inject(method = "onUseTick", at = @At("HEAD"))
    private void mcforall$pressed(Level level, LivingEntity who, int left, CallbackInfo info) {
        if (!level.isClientSide()) OwnItems.pressed((ItemStack) (Object) this, who, getUseDuration(who) - left);
    }

    @Inject(method = "releaseUsing", at = @At("HEAD"))
    private void mcforall$released(Level level, LivingEntity who, int left, CallbackInfo info) {
        if (!level.isClientSide()) OwnItems.released((ItemStack) (Object) this, who, getUseDuration(who) - left);
    }

    @Shadow
    public abstract int getUseDuration(LivingEntity who);

    //? if <1.21.3
    //~ @Inject(method = "getUseDuration", at = @At("HEAD"), cancellable = true)
    //~ private void mcforall$duration(LivingEntity who, CallbackInfoReturnable<Integer> info) {
    //~     OwnItems.Kind k = OwnItems.kind((ItemStack) (Object) this);
    //~     if (k != null && k.press() != null) info.setReturnValue(72000);
    //~ }
    //~
    //~ @Inject(method = "getUseAnimation", at = @At("HEAD"), cancellable = true)
    //~ private void mcforall$pose(CallbackInfoReturnable<net.minecraft.world.item.UseAnim> info) {
    //~     OwnItems.Kind k = OwnItems.kind((ItemStack) (Object) this);
    //~     if (k != null && k.drink()) info.setReturnValue(net.minecraft.world.item.UseAnim.DRINK);
    //~     if (k != null && k.press() != null) info.setReturnValue(net.minecraft.world.item.UseAnim.valueOf(k.press().pose().equals("horn") ? "TOOT_HORN" : k.press().pose().toUpperCase(java.util.Locale.ROOT)));
    //~ }
    //? end

    //? if >=1.21.5
    @Inject(method = "onCraftedBy", at = @At("HEAD"))
    private void mcforall$made(Player who, int count, CallbackInfo info) {
        Rules.item("made", who, (ItemStack) (Object) this);
    }
    //? else
    //~ @Inject(method = "onCraftedBy", at = @At("HEAD"))
    //~ private void mcforall$made(Level level, Player who, int count, CallbackInfo info) {
    //~     Rules.item("made", who, (ItemStack) (Object) this);
    //~ }
    //? end

    @Inject(method = "useOn", at = @At("HEAD"), cancellable = true)
    private void mcforall$place(UseOnContext at, CallbackInfoReturnable<InteractionResult> info) {
        InteractionResult done = OwnBlocks.place((ItemStack) (Object) this, at);
        if (done != null) info.setReturnValue(done);
    }
}
