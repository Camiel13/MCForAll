package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.client.EffectParticle;
import net.minecraft.client.particle.QuadParticleGroup;
import net.minecraft.client.particle.SingleQuadParticle;
import net.minecraft.client.renderer.culling.Frustum;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/** The game leaves out a particle whose middle is out of view. Ours can be many blocks large, so for them it looks at the whole of it. */
@Mixin(QuadParticleGroup.class)
abstract class QuadParticleGroupMixin {
    @WrapOperation(method = "extractRenderState", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/renderer/culling/Frustum;pointInFrustum(DDD)Z"))
    private boolean mcforall$large(Frustum view, double x, double y, double z, Operation<Boolean> seen, @Local SingleQuadParticle particle) {
        return particle instanceof EffectParticle p ? view.isVisible(p.whole()) : seen.call(view, x, y, z);
    }
}
