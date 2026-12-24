package mcforall.runtime.mixin;

import mcforall.runtime.OwnItems;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.phys.HitResult;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Tells where something comes down that an item of ours threw. */
@Mixin(Projectile.class)
abstract class ProjectileMixin {
    @Inject(method = "onHit", at = @At("HEAD"))
    private void mcforall$landed(HitResult on, CallbackInfo info) {
        OwnItems.landed((Projectile) (Object) this, on);
    }
}
