package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.ModifyExpressionValue;
import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/**
 * The game leaves out an entity when the 16 blocks around its feet are out of sight, or were not drawn yet. For something large that is not enough: a dragon whose feet are behind a pillar, or in air that the
 * game skipped, was gone as a whole. Large ones are drawn as soon as any part of them can be in view.
 */
//? if >=26.2
@Mixin(net.minecraft.client.renderer.extract.LevelExtractor.class)
//? else
//~ @Mixin(net.minecraft.client.renderer.LevelRenderer.class)
//? end
abstract class InSightMixin {
    //? if >=26.2
    @ModifyExpressionValue(method = "isEntityVisible", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/multiplayer/ClientLevel;isOutsideBuildHeight(I)Z"))
    //? else if >=1.21.9
    //~ @ModifyExpressionValue(method = "extractVisibleEntities", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/multiplayer/ClientLevel;isOutsideBuildHeight(I)Z"))
    //? else if >=1.21.2
    //~ @ModifyExpressionValue(method = "collectVisibleEntities", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/multiplayer/ClientLevel;isOutsideBuildHeight(I)Z"))
    //? else
    //~ @ModifyExpressionValue(method = "renderLevel", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/multiplayer/ClientLevel;isOutsideBuildHeight(I)Z"))
    //? end
    private boolean mcforall$large(boolean outside, @Local Entity entity) {
        return outside || entity instanceof CarriedMob mob && mob.definition().reach() * mob.getScale() > 3;
    }
}
