package mcforall.runtime.client;

import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.pipeline.TextureTarget;
import com.mojang.blaze3d.platform.GlStateManager;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.VertexFormat;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.RenderStateShard;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.resources.Identifier;

/** See the newest version of this file. Here a render type makes the copy, just before it draws. */
public final class SoftDepth {
    private static RenderTarget copy;
    private static boolean wanted;

    private SoftDepth() {}

    /** A soft particle is in view this frame. */
    static void want() {
        wanted = true;
    }

    static RenderType layer(Identifier sheet) {
        return RenderType.create("mcforall_effect", DefaultVertexFormat.PARTICLE, VertexFormat.Mode.QUADS, 262144, false, false,
                RenderType.CompositeState.builder().setShaderState(Shaders.EFFECT)
                        .setTextureState(new RenderStateShard.EmptyTextureStateShard(() -> bind(sheet), () -> RenderSystem.setShaderTexture(3, 0)))
                        .setTransparencyState(new RenderStateShard.TransparencyStateShard("mcforall_premultiplied", () -> {
                            RenderSystem.enableBlend();
                            RenderSystem.blendFunc(GlStateManager.SourceFactor.ONE, GlStateManager.DestFactor.ONE_MINUS_SRC_ALPHA);
                        }, () -> {
                            RenderSystem.disableBlend();
                            RenderSystem.defaultBlendFunc();
                        }))
                        .setCullState(RenderStateShard.NO_CULL).setWriteMaskState(RenderStateShard.COLOR_WRITE).setLightmapState(RenderStateShard.LIGHTMAP)
                        .setOutputState(RenderStateShard.PARTICLES_TARGET).createCompositeState(false));
    }

    /** As the game draws its own see-through particles, for a shader pack. */
    static RenderType plain(Identifier sheet) {
        Identifier t = ShaderPack.plain(sheet);
        return RenderType.create("mcforall_effect_plain", DefaultVertexFormat.PARTICLE, VertexFormat.Mode.QUADS, 262144, false, false,
                RenderType.CompositeState.builder().setShaderState(Shaders.PARTICLE)
                        .setTextureState(new RenderStateShard.TextureStateShard(t, false))
                        .setTransparencyState(RenderStateShard.TRANSLUCENT_TRANSPARENCY).setWriteMaskState(RenderStateShard.COLOR_WRITE)
                        .setLightmapState(RenderStateShard.LIGHTMAP).setOutputState(RenderStateShard.PARTICLES_TARGET).createCompositeState(false));
    }

    private static void bind(Identifier sheet) {
        RenderTarget main = Minecraft.getInstance().getMainRenderTarget();
        if (copy == null || copy.width != main.width || copy.height != main.height) {
            if (copy != null) copy.destroyBuffers();
            copy = new TextureTarget(main.width, main.height, true);
            wanted = true;
        }
        if (wanted) {
            copy.copyDepthFrom(main);
            wanted = false;
        }
        main.bindWrite(false);
        RenderSystem.setShaderTexture(0, sheet);
        RenderSystem.setShaderTexture(3, copy.getDepthTextureId());
    }
}
