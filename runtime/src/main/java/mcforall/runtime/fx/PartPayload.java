package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;

/** Tells a Java client with this mod that a part of an effect begins on its screen now. {@code part}: which, in the list of the effect. {@code at}, {@code yaw}: where
 * the effect is and which way ahead is, for a camera. {@code strength}: for this player. {@code on}: one more than the id of the entity that it goes along with, or 0. */
public record PartPayload(Identifier effect, int part, Vec3 at, float yaw, float scale, float strength, int on) implements CustomPacketPayload {
    public static final Type<PartPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "part"));
    public static final StreamCodec<RegistryFriendlyByteBuf, PartPayload> CODEC = StreamCodec.of((out, p) -> {
        out.writeIdentifier(p.effect);
        out.writeVarInt(p.part);
        out.writeDouble(p.at.x).writeDouble(p.at.y).writeDouble(p.at.z);
        out.writeFloat(p.yaw).writeFloat(p.scale).writeFloat(p.strength);
        out.writeVarInt(p.on);
    }, in -> new PartPayload(in.readIdentifier(), in.readVarInt(), new Vec3(in.readDouble(), in.readDouble(), in.readDouble()), in.readFloat(), in.readFloat(), in.readFloat(), in.readVarInt()));

    @Override
    public Type<PartPayload> type() {
        return TYPE;
    }
}
