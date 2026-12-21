package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;

/** Tells a Java client with this mod to play an effect at a place. {@code forward}: the way it goes.
 * {@code seed}: which shape, for effects that have a few. */
public record EffectPayload(Identifier effect, Vec3 at, Vec3 forward, float scale, float length, int seed, boolean whole) implements CustomPacketPayload {
    public static final Type<EffectPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "effect"));
    public static final StreamCodec<RegistryFriendlyByteBuf, EffectPayload> CODEC = StreamCodec.composite(
            Identifier.STREAM_CODEC, EffectPayload::effect,
            Vec3.STREAM_CODEC, EffectPayload::at,
            Vec3.STREAM_CODEC, EffectPayload::forward,
            ByteBufCodecs.FLOAT, EffectPayload::scale,
            ByteBufCodecs.FLOAT, EffectPayload::length,
            ByteBufCodecs.VAR_INT, EffectPayload::seed,
            ByteBufCodecs.BOOL, EffectPayload::whole, EffectPayload::new);

    @Override
    public Type<EffectPayload> type() {
        return TYPE;
    }
}
