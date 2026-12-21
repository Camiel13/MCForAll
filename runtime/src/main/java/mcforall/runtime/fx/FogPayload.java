package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;

import java.util.Optional;

/** Tells a Java client with this mod in which fog its player is, or that there is none. */
public record FogPayload(Optional<Identifier> fog) implements CustomPacketPayload {
    public static final Type<FogPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "fog"));
    public static final StreamCodec<RegistryFriendlyByteBuf, FogPayload> CODEC = StreamCodec.composite(
            ByteBufCodecs.optional(Identifier.STREAM_CODEC), FogPayload::fog, FogPayload::new);

    @Override
    public Type<FogPayload> type() {
        return TYPE;
    }
}
