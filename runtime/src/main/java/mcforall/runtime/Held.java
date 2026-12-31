package mcforall.runtime;

import io.netty.buffer.ByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;

/**
 * Whom a creature has in its claws or its mouth, or whom a crystal feeds. {@code who}: the number of that entity in its world. {@code at}: the locator where they hang or where the beam ends, or nothing
 * for its middle. {@code sight}: from how far a player who hangs there sees it, in blocks, or 0 through their own eyes; see {@link mcforall.runtime.fx.Grip}.
 */
public record Held(int who, String at, float sight) {
    public static final StreamCodec<ByteBuf, Held> STREAM_CODEC = StreamCodec.composite(ByteBufCodecs.VAR_INT, Held::who, ByteBufCodecs.STRING_UTF8, Held::at, ByteBufCodecs.FLOAT, Held::sight, Held::new);
}
