package mcforall.runtime.client;

import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;
import net.minecraft.resources.Identifier;

import java.lang.invoke.MethodHandle;
import java.lang.invoke.MethodHandles;
import java.lang.invoke.MethodType;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Iris draws the world with the shaders of a pack. It knows which of those belongs to each shader of the game, but not to ours: effects stay away and light is red. So while a pack is in use we draw as the
 * game does, from a second picture with ordinary transparency.
 */
final class ShaderPack {
    private static final MethodHandle USED = find();
    private static final Map<Identifier, Identifier> PLAIN = new ConcurrentHashMap<>();

    private ShaderPack() {}

    static boolean used() {
        if (USED == null) return false;
        try {
            return (boolean) USED.invoke();
        } catch (Throwable e) {
            return false;
        }
    }

    /** The picture to draw with while a pack is in use; the same one for a mod that was built before there was a second. */
    static Identifier plain(Identifier picture) {
        return PLAIN.computeIfAbsent(picture, p -> {
            Identifier other = p.withPath(path -> path.replace(".png", "_plain.png"));
            return Minecraft.getInstance().getResourceManager().getResource(other).isPresent() ? other : p;
        });
    }

    private static MethodHandle find() {
        if (!FabricLoader.getInstance().isModLoaded("iris")) return null;
        try {
            Class<?> api = Class.forName("net.irisshaders.iris.api.v0.IrisApi");
            Object it = api.getMethod("getInstance").invoke(null);
            return MethodHandles.publicLookup().findVirtual(api, "isShaderPackInUse", MethodType.methodType(boolean.class)).bindTo(it);
        } catch (ReflectiveOperationException e) {
            return null;
        }
    }
}
