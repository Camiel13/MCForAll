package mcforall.runtime;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;

import java.util.List;

/** Tells a Java client with this mod which status effects of ours its player has, all of them, whenever that changes. */
public record StatusPayload(List<One> all) implements CustomPacketPayload {
    public record One(Identifier id, int ticks, int level) {}

    public static final Type<StatusPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "status"));
    public static final StreamCodec<RegistryFriendlyByteBuf, StatusPayload> CODEC = StreamCodec.composite(
            StreamCodec.composite(Identifier.STREAM_CODEC, One::id, ByteBufCodecs.VAR_INT, One::ticks, ByteBufCodecs.VAR_INT, One::level, One::new).<RegistryFriendlyByteBuf>cast().apply(ByteBufCodecs.list()),
            StatusPayload::all, StatusPayload::new);

    @Override
    public Type<StatusPayload> type() {
        return TYPE;
    }
}
