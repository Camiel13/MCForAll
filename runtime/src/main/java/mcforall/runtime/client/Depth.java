package mcforall.runtime.client;

import com.mojang.blaze3d.GpuFormat;
import com.mojang.blaze3d.PrimitiveTopology;
import com.mojang.blaze3d.pipeline.ColorTargetState;
import com.mojang.blaze3d.pipeline.RenderPipeline;
import com.mojang.blaze3d.vertex.DefaultVertexFormat;
//? if >=26.4
//~ import net.minecraft.client.renderer.pipeline.RenderPipelines;
//? else
import mcforall.runtime.mixin.client.RenderPipelinesAccessor;
//? end
import net.minecraft.client.renderer.BindGroupLayouts;
import net.minecraft.client.renderer.rendertype.RenderSetup;
import net.minecraft.client.renderer.rendertype.RenderType;
import net.minecraft.resources.Identifier;

import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;

/** Draws no color, only how far away it is, where the texture has something: what comes after it is hidden behind that. */
final class Depth {
    private static final Map<Identifier, RenderType> TYPES = new ConcurrentHashMap<>();
    private static final RenderPipeline PIPELINE = RenderPipeline.builder(
            //? if >=26.4
            //~ RenderPipelines.MATRICES_FOG_SNIPPET)
            //? else
            RenderPipelinesAccessor.mcforall$matricesFog())
            //? end
            .withLocation(Identifier.fromNamespaceAndPath("mcforall", "pipeline/depth"))
            .withVertexShader("core/entity")
            .withFragmentShader("core/entity")
            .withShaderDefine("ALPHA_CUTOUT", 0.1f)
            .withShaderDefine("EMISSIVE")
            .withShaderDefine("NO_OVERLAY")
            .withShaderDefine("NO_CARDINAL_LIGHTING")
            .withBindGroupLayout(BindGroupLayouts.SAMPLER0)
            //? if >=26.2 <26.4
            .withColorTargetState(new ColorTargetState(Optional.empty(), GpuFormat.RGBA8_UNORM, 0))
            //? else if >=26.1
            //~ .withColorTargetState(new ColorTargetState(Optional.empty(), 0))
            //? else
            //~ .withColorWrite(false)
            //? end
            .withCull(false)
            .withVertexBinding(0, DefaultVertexFormat.ENTITY)
            .withPrimitiveTopology(PrimitiveTopology.QUADS)
            //? if >=26.1
            .withDepthStencilState(com.mojang.blaze3d.pipeline.DepthStencilState.DEFAULT)
            //? end
            .build();

    private Depth() {}

    static RenderType of(Identifier texture) {
        return TYPES.computeIfAbsent(texture, t ->
                //? if >=26.4
                //~ RenderType.create("mcforall_depth", RenderSetup.builder(stage -> PIPELINE).withTexture("Sampler0", t).createRenderSetup()));
                //? else if >=1.21.11
                RenderType.create("mcforall_depth", RenderSetup.builder(PIPELINE).withTexture("Sampler0", t).createRenderSetup()));
                //? else
                //~ RenderType.create("mcforall_depth", 1536, false, false, PIPELINE, RenderType.CompositeState.builder()
                        //~ .setTextureState(new net.minecraft.client.renderer.RenderStateShard.TextureStateShard(t, false)).createCompositeState(false)));
                //? end
    }
}
