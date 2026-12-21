package mcforall.runtime.mixin.client;

import mcforall.runtime.CarriedTypes;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.multiplayer.ClientPacketListener;
import net.minecraft.network.protocol.game.ClientboundAddEntityPacket;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Creates the real entity for a carrier, so its hitbox, seats and sounds are its own (see {@link CarriedTypes}). */
@Mixin(ClientPacketListener.class)
abstract class ClientPacketListenerMixin {
    @Shadow
    private ClientLevel level;

    @Inject(method = "createEntityFromPacket", at = @At("HEAD"), cancellable = true)
    private void mcforall$unpackCarrier(ClientboundAddEntityPacket packet, CallbackInfoReturnable<Entity> cir) {
        EntityType<?> real = CarriedTypes.unpack(packet.getType(), packet.getData());
        if (real != null) cir.setReturnValue(real.create(level, EntitySpawnReason.LOAD));
    }
}
