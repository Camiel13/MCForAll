package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;

/**
 * An effect that comes out of a place on a creature of ours: a ray out of its mouth, a flash at its claw. A client draws a creature a bit later than the server moves it, and its wings beat
 * by a clock of their own, so the client puts it where it draws that place. {@code whose}: the id of the creature. {@code place}: the name of the locator. {@code effect}: with the place that
 * the server calculated, for when the client does not know the creature.
 */
public record EffectFromPayload(int whose, String place, EffectPayload effect) implements CustomPacketPayload {
    public static final Type<EffectFromPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "effect_from"));
    public static final StreamCodec<RegistryFriendlyByteBuf, EffectFromPayload> CODEC = StreamCodec.of((out, p) -> {
        out.writeVarInt(p.whose);
        out.writeUtf(p.place);
        EffectPayload.CODEC.encode(out, p.effect);         // last: it reads what is left
    }, in -> new EffectFromPayload(in.readVarInt(), in.readUtf(), EffectPayload.CODEC.decode(in)));

    @Override
    public Type<EffectFromPayload> type() {
        return TYPE;
    }
}
