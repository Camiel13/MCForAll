package mcforall.runtime.mixin;

import mcforall.runtime.OwnItems;
import mcforall.runtime.Rules;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.stats.Stat;
import net.minecraft.stats.Stats;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Tells when a player has used an item of the game, at the moment that the game counts it. Items of ours tell it themselves. */
@Mixin(ServerPlayer.class)
abstract class ServerPlayerMixin {
    @Inject(method = "awardStat(Lnet/minecraft/stats/Stat;I)V", at = @At("HEAD"))
    private void mcforall$used(Stat<?> stat, int count, CallbackInfo info) {
        if (stat.getType() != Stats.ITEM_USED || !(stat.getValue() instanceof Item item)) return;
        ServerPlayer me = (ServerPlayer) (Object) this;
        for (InteractionHand hand : InteractionHand.values()) if (me.getItemInHand(hand).is(item) && OwnItems.kind(me.getItemInHand(hand)) != null) return;
        Rules.item("used", me, new ItemStack(item));
    }
}
