package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;

import java.util.Optional;

/** Tells a Java client with this mod which music plays now. {@code sound}: none is silence. {@code own}: whether the game's own music may play. {@code fade}: seconds. {@code loop}: whether it begins again by itself. */
public record MusicPayload(Optional<Identifier> sound, boolean own, float fade, boolean loop) implements CustomPacketPayload {
    public static final Type<MusicPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "music"));
    public static final StreamCodec<RegistryFriendlyByteBuf, MusicPayload> CODEC = StreamCodec.composite(ByteBufCodecs.optional(Identifier.STREAM_CODEC), MusicPayload::sound, ByteBufCodecs.BOOL, MusicPayload::own,
            ByteBufCodecs.FLOAT, MusicPayload::fade, ByteBufCodecs.BOOL, MusicPayload::loop, MusicPayload::new);

    @Override
    public Type<MusicPayload> type() {
        return TYPE;
    }
}
