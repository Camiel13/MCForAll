package mcforall.runtime.mixin;

import mcforall.runtime.behavior.Market;
import net.minecraft.world.entity.npc.wanderingtrader.WanderingTrader;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The game has just chosen what a wandering trader sells. */
@Mixin(WanderingTrader.class)
abstract class WanderingTraderMixin {
    @Inject(method = "updateTrades", at = @At("RETURN"))
    private void mcforall$stock(CallbackInfo info) {
        Market.stock((WanderingTrader) (Object) this, "minecraft:wandering_trader", 0);
    }
}
