package mcforall.runtime.mixin;

import mcforall.runtime.BodyPart;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.Parts;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(ServerLevel.class)
abstract class ServerLevelMixin {
    /** What makes a creature red, shake and cry out, on Java and on Bedrock. Not for a thing. */
    @Inject(method = "broadcastDamageEvent", at = @At("HEAD"), cancellable = true)
    private void mcforall$thing(Entity entity, DamageSource source, CallbackInfo info) {
        if (entity instanceof CarriedMob m && !m.definition().alive()) info.cancel();
    }

    /** A player who hits a body part sends its number; this finds it. */
    @Inject(method = "getEntityOrPart", at = @At("HEAD"), cancellable = true)
    private void mcforall$part(int id, CallbackInfoReturnable<Entity> info) {
        BodyPart p = Parts.get((ServerLevel) (Object) this, id);
        if (p != null) info.setReturnValue(p);
    }
}
