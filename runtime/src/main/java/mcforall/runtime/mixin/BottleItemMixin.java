package mcforall.runtime.mixin;

import mcforall.runtime.EndFight;
import net.minecraft.world.entity.AreaEffectCloud;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.item.BottleItem;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/** Dragon's breath of a creature that comes instead of the dragon goes into a bottle too. The question is in a lambda, whose name differs per version. */
@Mixin(BottleItem.class)
abstract class BottleItemMixin {
    @Redirect(method = "*", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/entity/AreaEffectCloud;getOwner()Lnet/minecraft/world/entity/LivingEntity;"))
    private static LivingEntity mcforall$breath(AreaEffectCloud cloud) {
        return EndFight.breathOf(cloud.getOwner());
    }
}
