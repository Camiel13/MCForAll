package mcforall.runtime.mixin;

import mcforall.runtime.BodyPart;
import mcforall.runtime.Parts;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** A player who hits a body part sends its number; this finds it. */
@Mixin(ServerLevel.class)
abstract class ServerLevelMixin {
    @Inject(method = "getEntityOrPart", at = @At("HEAD"), cancellable = true)
    private void mcforall$part(int id, CallbackInfoReturnable<Entity> info) {
        BodyPart p = Parts.get((ServerLevel) (Object) this, id);
        if (p != null) info.setReturnValue(p);
    }
}
