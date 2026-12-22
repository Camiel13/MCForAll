package mcforall.runtime.mixin.client;

import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.mojang.blaze3d.vertex.VertexConsumer;
import mcforall.runtime.client.FreeQuads;
import net.minecraft.client.particle.SingleQuadParticle;
import net.minecraft.client.renderer.state.level.QuadParticleRenderState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.ArrayList;
import java.util.List;

/**
 * Goes along in the list of squares, in its own place between them: a square without a place, whose height is the number of the shape to draw instead.
 * Around the whole method, because Sodium replaces what is in it, and would then draw a square that nobody can see.
 */
@Mixin(QuadParticleRenderState.class)
abstract class QuadParticleRenderStateMixin implements FreeQuads {
    @Unique
    private final List<float[]> mcforall$corners = new ArrayList<>();
    @Unique
    private final List<int[]> mcforall$colors = new ArrayList<>();

    @Shadow
    public abstract void add(SingleQuadParticle.Layer layer, float x, float y, float z, float qx, float qy, float qz, float qw, float size,
                             float u0, float u1, float v0, float v1, int color, int light);

    @Override
    public void mcforall$quad(SingleQuadParticle.Layer layer, float[] corners, int[] colors, int light) {
        mcforall$corners.add(corners);
        mcforall$colors.add(colors);
        add(layer, Float.NaN, mcforall$corners.size() - 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, colors[0], light);
    }

    @Inject(method = "clear", at = @At("HEAD"))
    private void mcforall$clear(CallbackInfo info) {
        mcforall$corners.clear();
        mcforall$colors.clear();
    }

    @WrapMethod(method = "renderRotatedQuad")
    private void mcforall$draw(VertexConsumer out, float x, float y, float z, float qx, float qy, float qz, float qw, float size,
                               float u0, float u1, float v0, float v1, int color, int light, Operation<Void> square) {
        if (!Float.isNaN(x)) {
            square.call(out, x, y, z, qx, qy, qz, qw, size, u0, u1, v0, v1, color, light);
            return;
        }
        if (y >= mcforall$corners.size()) return;
        float[] c = mcforall$corners.get((int) y);
        int[] colors = mcforall$colors.get((int) y);
        for (int i = 0; i < 4; i++) out.addVertex(c[5 * i], c[5 * i + 1], c[5 * i + 2]).setUv(c[5 * i + 3], c[5 * i + 4]).setColor(colors[i]).setLight(light);
    }
}
