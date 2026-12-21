package mcforall.runtime.mixin.client;

import com.mojang.blaze3d.pipeline.RenderPipeline;
import net.minecraft.client.renderer.RenderPipelines;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

/** Parts of vanilla's pipelines that ours build on. */
@Mixin(RenderPipelines.class)
public interface RenderPipelinesAccessor {
    @Accessor("MATRICES_FOG_SNIPPET")
    static RenderPipeline.Snippet mcforall$matricesFog() {
        throw new AssertionError();
    }

    @Accessor("PARTICLE_SNIPPET")
    static RenderPipeline.Snippet mcforall$particle() {
        throw new AssertionError();
    }
}
