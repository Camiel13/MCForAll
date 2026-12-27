package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.VertexFormat;
import net.minecraft.client.renderer.RenderStateShard;
import net.minecraft.client.renderer.RenderType;
import net.minecraft.resources.Identifier;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** See the newest version of this file. */
final class Depth extends RenderStateShard {
    private static final Map<Identifier, RenderType> TYPES = new ConcurrentHashMap<>();

    private Depth() {
        super("mcforall_depth", () -> {}, () -> {});
    }

    static RenderType of(Identifier texture) {
        return TYPES.computeIfAbsent(texture, t -> RenderType.create("mcforall_depth", DefaultVertexFormat.ENTITY, VertexFormat.Mode.QUADS, 1536, false, false,
                RenderType.CompositeState.builder().setShaderState(RENDERTYPE_ENTITY_CUTOUT_NO_CULL_SHADER).setTextureState(new TextureStateShard(t, false))
                        .setLightmapState(LIGHTMAP).setOverlayState(OVERLAY).setCullState(NO_CULL).setWriteMaskState(DEPTH_WRITE).createCompositeState(false)));
    }
}
