package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.VertexFormat;
import net.minecraft.client.renderer.RenderStateShard;
import net.minecraft.client.renderer.ShaderDefines;
import net.minecraft.client.renderer.ShaderProgram;
import net.minecraft.resources.Identifier;

/** Our shaders, for the versions that do not have render pipelines yet. */
final class Shaders {
    static final RenderStateShard.ShaderStateShard EFFECT = shader("effect", DefaultVertexFormat.PARTICLE), LIGHT = shader("light", DefaultVertexFormat.ENTITY);

    /** That of the game itself. */
    static final RenderStateShard.ShaderStateShard PARTICLE = new RenderStateShard.ShaderStateShard(net.minecraft.client.renderer.CoreShaders.PARTICLE);

    private Shaders() {}

    private static RenderStateShard.ShaderStateShard shader(String name, VertexFormat format) {
        return new RenderStateShard.ShaderStateShard(new ShaderProgram(Identifier.fromNamespaceAndPath("mcforall", "core/" + name), format, ShaderDefines.EMPTY));
    }
}
