package mcforall.runtime.client;

import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.VertexFormat;
import net.fabricmc.fabric.api.client.rendering.v1.CoreShaderRegistrationCallback;
import net.minecraft.client.renderer.RenderStateShard;
import net.minecraft.client.renderer.ShaderInstance;
import net.minecraft.resources.Identifier;

import java.io.IOException;

/** Our shaders, for the versions that do not have render pipelines yet. */
final class Shaders {
    private static ShaderInstance effect, light;
    static final RenderStateShard.ShaderStateShard EFFECT = new RenderStateShard.ShaderStateShard(() -> effect),
            LIGHT = new RenderStateShard.ShaderStateShard(() -> light),
            PARTICLE = new RenderStateShard.ShaderStateShard(net.minecraft.client.renderer.GameRenderer::getParticleShader);   // that of the game itself

    private Shaders() {}

    static void register() {
        CoreShaderRegistrationCallback.EVENT.register(context -> {
            load(context, "effect", DefaultVertexFormat.PARTICLE, s -> effect = s);
            load(context, "light", DefaultVertexFormat.ENTITY, s -> light = s);
        });
    }

    private static void load(CoreShaderRegistrationCallback.RegistrationContext context, String name, VertexFormat format,
                             java.util.function.Consumer<ShaderInstance> ready) throws IOException {
        context.register(Identifier.fromNamespaceAndPath("mcforall", name), format, ready);
    }
}
