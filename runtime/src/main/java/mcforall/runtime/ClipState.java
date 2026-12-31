package mcforall.runtime;

import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import io.netty.buffer.ByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;

/**
 * What an entity is playing. {@code base}: index of the looping clip under everything, -1 for the rest pose.
 * {@code action}: index of the clip on top, or -1. {@code sequence}: goes up with every action, so the same clip can
 * start again. {@code pose}: a second to freeze the action (on its base) at; -1 to play. {@code began}: the game time at which the action began, for who comes to see it halfway; -1 when
 * that is not known. It is not saved: in a world that is loaded again an action starts again.
 */
public record ClipState(int base, int action, int sequence, float pose, long began) {
    public static final int MAX_SEQUENCE = 255;

    public static final Codec<ClipState> CODEC = RecordCodecBuilder.create(i -> i.group(
            Codec.INT.fieldOf("base").forGetter(ClipState::base),
            Codec.INT.fieldOf("action").forGetter(ClipState::action),
            Codec.INT.fieldOf("sequence").forGetter(ClipState::sequence),
            Codec.FLOAT.fieldOf("pose").forGetter(ClipState::pose)).apply(i, ClipState::new));
    public static final StreamCodec<ByteBuf, ClipState> STREAM_CODEC = StreamCodec.composite(
            ByteBufCodecs.VAR_INT, ClipState::base,
            ByteBufCodecs.VAR_INT, ClipState::action,
            ByteBufCodecs.VAR_INT, ClipState::sequence,
            ByteBufCodecs.FLOAT, ClipState::pose,
            ByteBufCodecs.VAR_LONG, ClipState::began, ClipState::new);

    public ClipState(int base, int action, int sequence, float pose) {
        this(base, action, sequence, pose, -1);
    }

    public boolean posed() {
        return pose >= 0f;
    }

    public ClipState withBase(int base) {
        return new ClipState(base, action, sequence, pose, began);
    }

    /** Start an action, or stop the current one with -1. */
    public ClipState act(int action, float pose) {
        return new ClipState(base, action, (sequence + 1) % (MAX_SEQUENCE + 1), pose);
    }

    /** The same, begun at this game time. */
    public ClipState from(long time) {
        return new ClipState(base, action, sequence, pose, time);
    }
}
