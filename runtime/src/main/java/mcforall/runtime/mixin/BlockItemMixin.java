package mcforall.runtime.mixin;

import mcforall.runtime.Rules;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.context.BlockPlaceContext;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Tells when a player has put down a block. */
@Mixin(BlockItem.class)
abstract class BlockItemMixin {
    @Inject(method = "place", at = @At("RETURN"))
    private void mcforall$placed(BlockPlaceContext at, CallbackInfoReturnable<InteractionResult> info) {
        if (!info.getReturnValue().consumesAction() || !(at.getPlayer() instanceof ServerPlayer p)) return;
        Rules.block("placed", p, at.getClickedPos(), at.getLevel().getBlockState(at.getClickedPos()));
    }
}
