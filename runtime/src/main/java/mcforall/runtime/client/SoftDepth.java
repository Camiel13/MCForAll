package mcforall.runtime.client;

import com.mojang.blaze3d.GpuFormat;
import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.pipeline.TextureTarget;
import com.mojang.blaze3d.systems.RenderPass;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.textures.FilterMode;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.feature.QuadParticleFeatureRenderer;

import java.util.List;

/**
 * How far away everything behind the particles is, so that mist and smoke fade out where they meet the ground, a wall or a
 * creature instead of being cut off in a line. A copy, because a picture cannot be read while it is drawn into.
 */
public final class SoftDepth {
    static final String SAMPLER = "McfaDepth";
    private static RenderTarget copy;

    private SoftDepth() {}

    /** Before a group of particles is drawn, outside of a render pass. Only costs something when there are any of ours. */
    public static void prepare(List<QuadParticleFeatureRenderer.Submit> group) {
        boolean ours = group.stream().anyMatch(s -> s.translucent() && !s.particles().isEmpty()
                && s.particles().layers().stream().anyMatch(l -> l.pipeline() == EffectParticle.PIPELINE));
        if (!ours) return;
        RenderTarget main = Minecraft.getInstance().gameRenderer.mainRenderTarget();
        if (copy == null) copy = new TextureTarget("mcforall depth", main.width, main.height, true, GpuFormat.RGBA8_UNORM);
        if (copy.width != main.width || copy.height != main.height) copy.resize(main.width, main.height);
        copy.copyDepthFrom(main);
    }

    /** Inside the render pass, before the first layer. */
    public static void bind(RenderPass pass) {
        if (copy != null) pass.bindTexture(SAMPLER, copy.getDepthTextureView(), RenderSystem.getSamplerCache().getClampToEdge(FilterMode.NEAREST));
    }
}
