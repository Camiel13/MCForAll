package mcforall.runtime.mixin;

import mcforall.runtime.Guests;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.network.ServerConfigurationPacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Pseudo;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Just before Fabric looks whether a player without Fabric can do without what the mods added: a Bedrock player can do without kinds of creatures, see {@link Guests}. */
@Pseudo
@Mixin(targets = "net.fabricmc.fabric.impl.registry.sync.RegistrySyncManager", remap = false)
public abstract class RegistrySyncMixin {
    @Inject(method = "configureClient", at = @At(value = "INVOKE", target = "Lnet/fabricmc/fabric/impl/registry/sync/RegistrySyncManager;areAllRegistriesOptional(Ljava/util/Map;)Z"),
            cancellable = true, require = 0)
    private static void mcforall$letIn(ServerConfigurationPacketListenerImpl who, MinecraftServer server, CallbackInfo done) {
        if (Guests.letIn(((ConnectionAccessor) who).mcforall$connection())) done.cancel();
    }
}
