package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.sugar.Local;
import mcforall.runtime.client.Haze;
import net.minecraft.client.Camera;
import net.minecraft.client.renderer.fog.FogData;
import net.minecraft.client.renderer.fog.FogRenderer;
import org.joml.Vector4f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

@Mixin(FogRenderer.class)
abstract class FogRendererMixin {
    /** Before the game reads the numbers to send them to the graphics card, and with the color that the sky also gets. */
    @Inject(method = "setupFog", at = @At(value = "INVOKE", target = "Lcom/mojang/blaze3d/systems/RenderSystem;getDevice()Lcom/mojang/blaze3d/systems/GpuDevice;"))
    private void mcforall$zone(CallbackInfoReturnable<Vector4f> info, @Local(argsOnly = true) Camera camera, @Local FogData fog, @Local Vector4f color) {
        Haze.Air air = new Haze.Air();
        air.red = color.x;
        air.green = color.y;
        air.blue = color.z;
        air.start = fog.environmentalStart;
        air.end = fog.environmentalEnd;
        air.edge = fog.renderDistanceEnd;
        air.sky = fog.skyEnd;
        air.clouds = fog.cloudEnd;
        Haze.apply(air, camera);
        color.set(air.red, air.green, air.blue, color.w);
        fog.environmentalStart = air.start;
        fog.environmentalEnd = air.end;
        fog.skyEnd = air.sky;
        fog.cloudEnd = air.clouds;
    }
}
