package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.client.EffectParticle;
import mcforall.runtime.client.FarFirst;
import net.minecraft.client.Camera;
import net.minecraft.client.particle.QuadParticleGroup;
import net.minecraft.client.particle.SingleQuadParticle;
import net.minecraft.client.renderer.culling.Frustum;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

import java.util.Iterator;
import java.util.Queue;

/** The game leaves out a particle whose middle is out of view. Ours can be many blocks large, so for them it looks at the whole of it. They are drawn from far to near. */
@Mixin(QuadParticleGroup.class)
abstract class QuadParticleGroupMixin {
    @WrapOperation(method = "extractRenderState", at = @At(value = "INVOKE", target = "Ljava/util/Queue;iterator()Ljava/util/Iterator;"))
    private Iterator<SingleQuadParticle> mcforall$farFirst(Queue<SingleQuadParticle> all, Operation<Iterator<SingleQuadParticle>> plain, @Local(argsOnly = true) Camera camera, @Local(argsOnly = true) float partialTick) {
        return FarFirst.of(all, camera, partialTick);
    }

    @WrapOperation(method = "extractRenderState", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/renderer/culling/Frustum;pointInFrustum(DDD)Z"))
    private boolean mcforall$large(Frustum view, double x, double y, double z, Operation<Boolean> seen, @Local SingleQuadParticle particle) {
        return particle instanceof EffectParticle p ? view.isVisible(p.whole()) : seen.call(view, x, y, z);
    }
}
