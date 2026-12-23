package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;

/** Tells a Java client with this mod to play an effect at a place. {@code forward}: the way it goes, and {@code reach}: how far its lines go, or 0 for as they were drawn.
 * {@code seed}: which shape, for effects that have a few. {@code on}: one more than the id of the entity that it goes along with, or 0. {@code ahead}: which way
 * ahead is over the ground, in degrees, when that does not follow from the rest: for marks of an effect that goes up. Else NaN. */
public record EffectPayload(Identifier effect, Vec3 at, Vec3 forward, float reach, float scale, float length, int seed, int on, float ahead) implements CustomPacketPayload {
    public static final Type<EffectPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "effect"));
    public static final StreamCodec<RegistryFriendlyByteBuf, EffectPayload> CODEC = StreamCodec.of((out, p) -> {
        out.writeIdentifier(p.effect);
        write(out, p.at);
        write(out, p.forward);
        out.writeFloat(p.reach).writeFloat(p.scale).writeFloat(p.length);
        out.writeVarInt(p.seed);
        out.writeVarInt(p.on);
        if (!Float.isNaN(p.ahead)) out.writeFloat(p.ahead);          // as the time in PartPayload: an older client would not read it
    }, in -> new EffectPayload(in.readIdentifier(), read(in), read(in), in.readFloat(), in.readFloat(), in.readFloat(), in.readVarInt(), in.readVarInt(), in.isReadable() ? in.readFloat() : Float.NaN));

    private static void write(RegistryFriendlyByteBuf out, Vec3 v) {
        out.writeDouble(v.x).writeDouble(v.y).writeDouble(v.z);
    }

    private static Vec3 read(RegistryFriendlyByteBuf in) {
        return new Vec3(in.readDouble(), in.readDouble(), in.readDouble());
    }

    @Override
    public Type<EffectPayload> type() {
        return TYPE;
    }
}
