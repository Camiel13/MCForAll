package mcforall.runtime.fx;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaternionf;

import java.util.ArrayList;
import java.util.List;

/** Where the bodies near a player are after one tick, for Java clients with this mod. The game itself sends places now and then, and how something lies apart from that: then a crate
 *  turns before it arrives, and what only touches is seen in each other. */
public record PlacesPayload(List<Place> places) implements CustomPacketPayload {
    /** {@code last}: it lies still from now on. */
    public record Place(int id, Vec3 at, Quaternionf turn, boolean last) {}

    public static final Type<PlacesPayload> TYPE = new Type<>(Identifier.fromNamespaceAndPath("mcforall", "places"));
    private static final float FINE = 32767;
    public static final StreamCodec<RegistryFriendlyByteBuf, PlacesPayload> CODEC = StreamCodec.of((out, p) -> {
        out.writeVarInt(p.places.size());
        for (Place one : p.places) {
            out.writeVarInt(one.id);
            out.writeDouble(one.at.x).writeDouble(one.at.y).writeDouble(one.at.z);
            for (float v : new float[]{one.turn.x, one.turn.y, one.turn.z, one.turn.w}) out.writeShort(Math.round(v * FINE));
            out.writeBoolean(one.last);
        }
    }, in -> {
        List<Place> places = new ArrayList<>();
        for (int n = Math.min(in.readVarInt(), Bodies.MOST * 4); n > 0; n--) {
            places.add(new Place(in.readVarInt(), new Vec3(in.readDouble(), in.readDouble(), in.readDouble()),
                    new Quaternionf(in.readShort() / FINE, in.readShort() / FINE, in.readShort() / FINE, in.readShort() / FINE).normalize(), in.readBoolean()));
        }
        return new PlacesPayload(places);
    });

    @Override
    public Type<PlacesPayload> type() {
        return TYPE;
    }
}
