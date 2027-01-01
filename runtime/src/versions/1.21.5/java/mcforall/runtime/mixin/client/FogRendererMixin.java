package mcforall.runtime.mixin.client;

import mcforall.runtime.client.Haze;
import net.minecraft.client.Camera;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.renderer.FogParameters;
import net.minecraft.client.renderer.FogRenderer;
import org.joml.Vector4f;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** The color comes first, and the sky gets it too. The distances follow, for the sky and for the world. */
@Mixin(FogRenderer.class)
abstract class FogRendererMixin {
    @Inject(method = "computeFogColor", at = @At("RETURN"))
    private static void mcforall$color(Camera camera, float partialTick, ClientLevel level, int renderDistance, float darken, CallbackInfoReturnable<Vector4f> info) {
        Vector4f color = info.getReturnValue();
        Haze.Air air = new Haze.Air();
        air.red = color.x;
        air.green = color.y;
        air.blue = color.z;
        air.end = air.edge = 1;
        Haze.apply(air, camera);
        color.set(air.red, air.green, air.blue, color.w);
    }

    @Inject(method = "setupFog", at = @At("RETURN"), cancellable = true)
    private static void mcforall$zone(Camera camera, FogRenderer.FogMode mode, Vector4f color, float far, boolean thick, float partialTick,
                                      CallbackInfoReturnable<FogParameters> info) {
        FogParameters fog = info.getReturnValue();
        if (fog == FogParameters.NO_FOG) return;
        Haze.Air air = new Haze.Air();
        air.start = fog.start();
        air.end = fog.end();
        air.edge = Math.max(air.end, far);               // a fight with a boss has fog of half as far
        Haze.apply(air, camera);
        info.setReturnValue(new FogParameters(air.start, air.end, fog.shape(), fog.red(), fog.green(), fog.blue(), fog.alpha()));
    }
}
