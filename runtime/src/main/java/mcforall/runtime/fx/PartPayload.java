package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;

/** Tells a Java client with this mod that a part of an effect begins on its screen now. {@code part}: which, in the list of the effect. {@code at}, {@code yaw}: where
 * the effect is and which way ahead is, for a camera. {@code strength}: for this player. {@code on}: one more than the id of the entity that it goes along with, or 0. {@code late}: how many
 * seconds ago it began, for who comes in halfway. Without a part (-1) everything is given back, see {@link Scenes#release}. */
public record PartPayload(Identifier effect, int part, Vec3 at, float yaw, float scale, float strength, int on, float late) implements CustomPacketPayload {
    public static final Type<PartPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "part"));
    public static final StreamCodec<RegistryFriendlyByteBuf, PartPayload> CODEC = StreamCodec.of((out, p) -> {
        out.writeIdentifier(p.effect);
        out.writeVarInt(p.part);
        out.writeDouble(p.at.x).writeDouble(p.at.y).writeDouble(p.at.z);
        out.writeFloat(p.yaw).writeFloat(p.scale).writeFloat(p.strength);
        out.writeVarInt(p.on);
        if (p.late > 0) out.writeFloat(p.late);          // a client with an older runtime does not know it, and would be sent away for bytes that it does not read
    }, in -> new PartPayload(in.readIdentifier(), in.readVarInt(), new Vec3(in.readDouble(), in.readDouble(), in.readDouble()), in.readFloat(), in.readFloat(), in.readFloat(), in.readVarInt(), in.isReadable() ? in.readFloat() : 0));

    @Override
    public Type<PartPayload> type() {
        return TYPE;
    }
}
