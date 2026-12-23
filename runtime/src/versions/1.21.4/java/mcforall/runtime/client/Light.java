package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.VertexFormat;
import net.minecraft.client.renderer.RenderStateShard;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.resources.Identifier;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** Draws a texture as light: its color is added to what is behind it, at full brightness. Vanilla's "eyes" only mixes. */
final class Light {
    private static final Map<Identifier, RenderType> TYPES = new ConcurrentHashMap<>();

    private Light() {}

    static RenderType of(Identifier texture) {
        if (ShaderPack.used()) return RenderType.eyes(texture);           // it adds here too, but up to a strength of 1
        return TYPES.computeIfAbsent(texture, t -> RenderType.create("mcforall_light", DefaultVertexFormat.ENTITY, VertexFormat.Mode.QUADS, 1536, false, true,
                RenderType.CompositeState.builder().setShaderState(Shaders.LIGHT)
                        .setTextureState(new RenderStateShard.TextureStateShard(t, false))
                        .setTransparencyState(RenderStateShard.ADDITIVE_TRANSPARENCY).setCullState(RenderStateShard.NO_CULL)
                        .setWriteMaskState(RenderStateShard.COLOR_WRITE).createCompositeState(false)));
    }

    /** Vertex color for a strength from 0 to 2. */
    static int color(float strength) {
        int v = Math.clamp(Math.round(strength * (ShaderPack.used() ? 255 : 127.5f)), 0, 255);
        return 0xFF000000 | v << 16 | v << 8 | v;
    }
}
