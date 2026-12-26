package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.client.FarFirst;
import net.minecraft.client.Camera;
import net.minecraft.client.Minecraft;
import net.minecraft.client.particle.Particle;
import net.minecraft.client.particle.ParticleEngine;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.Iterator;
import java.util.Queue;

/** Ours are drawn from far to near. */
@Mixin(ParticleEngine.class)
abstract class ParticleEngineMixin {
    @WrapOperation(method = "render", at = @At(value = "INVOKE", target = "Ljava/util/Queue;iterator()Ljava/util/Iterator;"))
    private Iterator<Particle> mcforall$farFirst(Queue<Particle> all, Operation<Iterator<Particle>> plain, @Local(argsOnly = true) Camera camera, @Local(argsOnly = true) float partialTick) {
        return FarFirst.of(all, camera, partialTick);
    }

    @Inject(method = "render", at = @At("TAIL"))
    private void mcforall$draw(CallbackInfo info) {
        Minecraft.getInstance().renderBuffers().bufferSource().endBatch();
    }
}
