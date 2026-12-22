package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import com.mojang.blaze3d.systems.RenderSystem;
import net.minecraft.client.Camera;
import net.minecraft.client.particle.ParticleEngine;
import net.minecraft.client.renderer.LevelRenderer;
import net.minecraft.client.renderer.LightTexture;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The game draws the clouds after the particles, so clouds far away came over smoke that is near, which looked like holes in it. Here the particles wait for them. */
@Mixin(LevelRenderer.class)
abstract class LevelRendererMixin {
    @Unique private Runnable mcforall$particles;

    /** The second of two: the first is for "fabulous" graphics, which put everything in order later. */
    @WrapOperation(method = "renderLevel", at = @At(value = "INVOKE", ordinal = 1,
            target = "Lnet/minecraft/client/particle/ParticleEngine;render(Lnet/minecraft/client/renderer/LightTexture;Lnet/minecraft/client/Camera;F)V"))
    private void mcforall$keep(ParticleEngine engine, LightTexture light, Camera camera, float partial, Operation<Void> render) {
        mcforall$particles = () -> render.call(engine, light, camera, partial);
    }

    @Inject(method = "renderLevel", at = @At(value = "INVOKE", ordinal = 1,
            target = "Lnet/minecraft/client/renderer/LevelRenderer;renderSnowAndRain(Lnet/minecraft/client/renderer/LightTexture;FDDD)V"))
    private void mcforall$now(CallbackInfo info) {
        Runnable draw = mcforall$particles;
        mcforall$particles = null;
        if (draw == null) return;
        draw.run();
        RenderSystem.depthMask(false);                 // as the game had it, for the rain
    }
}
