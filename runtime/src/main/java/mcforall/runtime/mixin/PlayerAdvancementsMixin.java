package mcforall.runtime.mixin;

import mcforall.runtime.Rules;
import net.minecraft.advancements.AdvancementHolder;
import net.minecraft.advancements.AdvancementProgress;
import net.minecraft.server.PlayerAdvancements;
import net.minecraft.server.level.ServerPlayer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Tells when somebody has earned an advancement. Those without a place on a page, such as for recipes, are none to a player. */
@Mixin(PlayerAdvancements.class)
abstract class PlayerAdvancementsMixin {
    @Shadow
    private ServerPlayer player;

    @Shadow
    public abstract AdvancementProgress getOrStartProgress(AdvancementHolder it);

    @Inject(method = "award", at = @At("RETURN"))
    private void mcforall$earned(AdvancementHolder it, String criterion, CallbackInfoReturnable<Boolean> info) {
        if (info.getReturnValue() && it.value().display().isPresent() && getOrStartProgress(it).isDone()) Rules.earned(player, it.id());
    }
}
