package mcforall.runtime.client;

import com.mojang.blaze3d.GpuFormat;
import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.pipeline.TextureTarget;
import com.mojang.blaze3d.systems.RenderPass;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.textures.FilterMode;
import net.minecraft.client.Minecraft;
//? if <1.21.9
//~ import net.minecraft.client.renderer.RenderStateShard;
//~ import net.minecraft.client.renderer.RenderType;
//~ import net.minecraft.resources.Identifier;
//? end

/**
 * How far away everything behind the particles is, so that mist and smoke fade out where they meet the ground, a wall or a
 * creature instead of being cut off in a line. A copy, because a picture cannot be read while it is drawn into.
 */
public final class SoftDepth {
    static final String SAMPLER = "Sampler3";
    //? if >=26.3
    //~ static final com.mojang.renderpearl.api.pipeline.BindGroupLayout LAYOUT = com.mojang.renderpearl.api.pipeline.BindGroupLayout.builder()
            //~ .withUniform(SAMPLER, com.mojang.renderpearl.api.pipeline.UniformType.COMBINED_IMAGE_SAMPLER).build();
    //? end
    private static RenderTarget copy;
    private static boolean wanted;

    private SoftDepth() {}

    /** A soft particle is in view this frame. */
    static void want() {
        wanted = true;
    }

    /** Whether to copy at all this frame. */
    public static boolean wanted() {
        return wanted;
    }

    /** Before the particles are drawn, outside of a render pass. */
    public static void prepare() {
        if (!wanted) return;
        wanted = false;
        RenderTarget main = Minecraft.getInstance().gameRenderer.mainRenderTarget();
        if (copy == null) copy = target(main, main.width, main.height);
        if (copy.width != main.width || copy.height != main.height) copy.resize(main.width, main.height);
        copy.copyDepthFrom(main);
    }

    private static RenderTarget target(RenderTarget main, int width, int height) {
        //? if >=26.3
        //~ return new TextureTarget("mcforall depth", width, height, GpuFormat.RGBA8_UNORM, main.getDepthTexture().getFormat());
        //? else
        return new TextureTarget("mcforall depth", width, height, true, GpuFormat.RGBA8_UNORM);
        //? end
    }

    //? if <1.21.9
    /** These versions draw particles with a render type, which makes the copy just before it opens its render pass. */
    //~ static RenderType layer(Identifier sheet) {
        //~ return RenderType.create("mcforall_effect", 262144, false, false, EffectParticle.PIPELINE, RenderType.CompositeState.builder()
                //~ .setTextureState(new RenderStateShard.EmptyTextureStateShard(() -> {
                    //~ prepare();
                    //~ if (copy == null) copy = target(Minecraft.getInstance().getMainRenderTarget(), 1, 1);
                    //~ RenderSystem.setShaderTexture(0, Minecraft.getInstance().getTextureManager().getTexture(sheet).getTextureView());
                    //~ RenderSystem.setShaderTexture(3, copy.getDepthTextureView());
                //~ }, () -> RenderSystem.setShaderTexture(3, null)))
                //~ .setOutputState(RenderStateShard.PARTICLES_TARGET).setLightmapState(RenderStateShard.LIGHTMAP).createCompositeState(false));
    //~ }

    //~ /** As the game draws its own see-through particles, for a shader pack. */
    //~ static RenderType plain(Identifier sheet) {
        //~ return RenderType.translucentParticle(ShaderPack.plain(sheet));
    //~ }
    //? end

    /** Inside the render pass, before the first layer. Also for the particles of the game, which do not look at it: something small will do until there is a soft one. */
    public static void bind(RenderPass pass) {
        if (copy == null) copy = target(Minecraft.getInstance().gameRenderer.mainRenderTarget(), 1, 1);
        //? if >=26.3
        //~ pass.setUniform(SAMPLER, copy.getDepthTextureView(), RenderSystem.getSamplerCache().getClampToEdge(FilterMode.NEAREST));
        //? else
        pass.bindTexture(SAMPLER, copy.getDepthTextureView(), RenderSystem.getSamplerCache().getClampToEdge(FilterMode.NEAREST));
        //? end
    }
}
