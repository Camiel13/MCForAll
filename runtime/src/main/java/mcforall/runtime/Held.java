package mcforall.runtime;

import io.netty.buffer.ByteBuf;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.network.codec.StreamCodec;

/** Whom a creature has in its claws or its mouth. {@code who}: the number of that entity in its world. {@code at}: the locator where they hang. */
public record Held(int who, String at) {
    public static final StreamCodec<ByteBuf, Held> STREAM_CODEC = StreamCodec.composite(ByteBufCodecs.VAR_INT, Held::who, ByteBufCodecs.STRING_UTF8, Held::at, Held::new);
}
