package mcforall.runtime.client;

import com.mojang.blaze3d.PrimitiveTopology;
import com.mojang.blaze3d.pipeline.BlendFunction;
import com.mojang.blaze3d.pipeline.ColorTargetState;
import com.mojang.blaze3d.pipeline.DepthStencilState;
import com.mojang.blaze3d.pipeline.RenderPipeline;
import com.mojang.blaze3d.platform.CompareOp;
import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import mcforall.runtime.mixin.client.RenderPipelinesAccessor;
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

    private Light() {}

    static RenderType of(Identifier texture) {
        return TYPES.computeIfAbsent(texture, t -> RenderType.create("mcforall_light",
                RenderSetup.builder(PIPELINE).withTexture("Sampler0", t).createRenderSetup()));
    }

    /** Vertex color for a strength from 0 to 2. */
    static int color(float strength) {
        int v = Math.clamp(Math.round(strength * 127.5f), 0, 255);
        return 0xFF000000 | v << 16 | v << 8 | v;
    }
}
