package mcforall.runtime;

import net.fabricmc.loader.api.FabricLoader;
import org.objectweb.asm.tree.ClassNode;
import org.spongepowered.asm.mixin.extensibility.IMixinConfigPlugin;
import org.spongepowered.asm.mixin.extensibility.IMixinInfo;

import java.util.List;
import java.util.Set;

/** Leaves out what changes Geyser when it is not there, or every log would begin with a warning about a class that nobody misses. */
public final class WithGeyser implements IMixinConfigPlugin {
    @Override
    public boolean shouldApplyMixin(String target, String mixin) {     // the versions before 26.1 write a class with slashes
        return !target.replace('/', '.').startsWith("org.geysermc.") || FabricLoader.getInstance().isModLoaded("geyser-fabric");
    }

    @Override
    public void onLoad(String mixins) {}

    @Override
    public String getRefMapperConfig() {
        return null;
    }

    @Override
    public void acceptTargets(Set<String> mine, Set<String> others) {}

    @Override
    public List<String> getMixins() {
        return null;
    }

    @Override
    public void preApply(String target, ClassNode node, String mixin, IMixinInfo info) {}

    @Override
    public void postApply(String target, ClassNode node, String mixin, IMixinInfo info) {}
}
