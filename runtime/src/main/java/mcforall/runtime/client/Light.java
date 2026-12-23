package mcforall.runtime.client;

import com.mojang.blaze3d.PrimitiveTopology;
import com.mojang.blaze3d.pipeline.BlendFunction;
import com.mojang.blaze3d.pipeline.ColorTargetState;
import com.mojang.blaze3d.pipeline.DepthStencilState;
import com.mojang.blaze3d.pipeline.RenderPipeline;
import com.mojang.blaze3d.platform.CompareOp;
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
import java.util.concurrent.ConcurrentHashMap;

/** Draws a texture as light: its color is added to what is behind it, at full brightness. Vanilla's "eyes" only mixes. */
final class Light {
    private static final Identifier SHADER = Identifier.fromNamespaceAndPath("mcforall", "core/light");
    private static final Map<Identifier, RenderType> TYPES = new ConcurrentHashMap<>();
    //? if >=26.4
    //~ /** {@code stage}: for the option "improved transparency", which sorts everything see-through per pixel; null without it. */
    //~ private static RenderPipeline pipeline(net.minecraft.client.renderer.oit.OitStage stage) {
        //~ return RenderPipelines.dynamicPipeline(stage, "mcforall_light", s -> RenderPipelines.finishDynamicPipeline(
                //~ RenderPipeline.builder(RenderPipelines.MATRICES_FOG_SNIPPET).withVertexShader("core/entity").withFragmentShader(SHADER)
                        //~ .withShaderDefine("EMISSIVE").withShaderDefine("NO_OVERLAY").withShaderDefine("NO_CARDINAL_LIGHTING")
                        //~ .withBindGroupLayout(BindGroupLayouts.SAMPLER0).withCull(false)
                        //~ .withVertexBinding(0, DefaultVertexFormat.ENTITY).withPrimitiveTopology(PrimitiveTopology.QUADS),
                //~ "mcforall_light", true, s, plain -> plain.withColorTargetState(new ColorTargetState(BlendFunction.ADDITIVE))
                        //~ .withDepthStencilState(new DepthStencilState(CompareOp.GREATER_THAN_OR_EQUAL, false)),
                //~ sorted -> sorted.withShaderDefine("OIT_ADDITIVE"), null, null));
    //~ }
    //? else
    private static final RenderPipeline PIPELINE = RenderPipeline.builder(RenderPipelinesAccessor.mcforall$matricesFog())
            .withLocation(Identifier.fromNamespaceAndPath("mcforall", "pipeline/light"))
            .withVertexShader("core/entity")
            .withFragmentShader(SHADER)
            .withShaderDefine("EMISSIVE")
            .withShaderDefine("NO_OVERLAY")
            .withShaderDefine("NO_CARDINAL_LIGHTING")
            .withBindGroupLayout(BindGroupLayouts.SAMPLER0)
            .withColorTargetState(new ColorTargetState(BlendFunction.ADDITIVE))
            .withCull(false)
            .withVertexBinding(0, DefaultVertexFormat.ENTITY)
            .withPrimitiveTopology(PrimitiveTopology.QUADS)
            .withDepthStencilState(new DepthStencilState(CompareOp.GREATER_THAN_OR_EQUAL, false))
            .build();
    //? end

    //? if >=26.3 <26.4
    //~ private static final net.minecraft.client.renderer.oit.OitPipelineSet SORTED = net.minecraft.client.renderer.oit.OitPipelineSet.builder("mcforall_light",
            //~ RenderPipeline.builder(RenderPipelinesAccessor.mcforall$sortedEntity()).withFragmentShader(SHADER).withCull(false)
                    //~ .withShaderDefine("EMISSIVE").withShaderDefine("NO_OVERLAY").withShaderDefine("NO_CARDINAL_LIGHTING").withShaderDefine("OIT_ADDITIVE")).build();
    //? end

    private Light() {}

    static RenderType of(Identifier texture) {
        if (ShaderPack.used()) return net.minecraft.client.renderer.rendertype.RenderTypes.eyes(ShaderPack.plain(texture));
        return TYPES.computeIfAbsent(texture, t ->
                //? if >=26.4
                //~ RenderType.create("mcforall_light", RenderSetup.builder(Light::pipeline).withTexture("Sampler0", t).createRenderSetup()));
                //? else if >=26.3
                //~ RenderType.create("mcforall_light", RenderSetup.builder(PIPELINE).setOitPipelines(SORTED).withTexture("Sampler0", t).createRenderSetup()));
                //? else if >=1.21.11
                RenderType.create("mcforall_light", RenderSetup.builder(PIPELINE).withTexture("Sampler0", t).createRenderSetup()));
                //? else
                //~ RenderType.create("mcforall_light", 1536, false, true, PIPELINE, RenderType.CompositeState.builder()
                        //~ .setTextureState(new net.minecraft.client.renderer.RenderStateShard.TextureStateShard(t, false)).createCompositeState(false)));
                //? end
    }

    /** Vertex color for a strength from 0 to 2; a shader pack stops at 1. */
    static int color(float strength) {
        int v = Math.clamp(Math.round(strength * (ShaderPack.used() ? 255 : 127.5f)), 0, 255);
        return 0xFF000000 | v << 16 | v << 8 | v;
    }
}
