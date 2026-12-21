package mcforall.runtime.fx;

import com.mojang.serialization.Codec;
import net.minecraft.core.HolderLookup;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.NbtOps;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.datafix.DataFixTypes;
import net.minecraft.world.level.saveddata.SavedData;

import java.util.Optional;
import java.util.function.Supplier;

/** Saves data of a world through a codec, as newer versions of the game do by themselves. */
public record SavedDataType<T extends SavedDataType.Old>(String id, Supplier<T> empty, Codec<T> codec, DataFixTypes fixes) {
    public abstract static class Old extends SavedData {
        private SavedDataType<?> type;

        @Override
        public CompoundTag save(CompoundTag tag, HolderLookup.Provider registries) {
            type.write(this, tag);
            return tag;
        }
    }

    T in(ServerLevel level) {
        T data = level.getDataStorage().computeIfAbsent(new SavedData.Factory<>(empty, (tag, registries) -> read(tag, "saved", codec).orElseGet(empty), fixes), id);
        ((Old) data).type = this;
        return data;
    }

    @SuppressWarnings("unchecked")
    private void write(Old data, CompoundTag tag) {
        store(tag, "saved", codec, (T) data);
    }

    public static <V> void store(CompoundTag tag, String name, Codec<V> codec, V value) {
        codec.encodeStart(NbtOps.INSTANCE, value).result().ifPresent(t -> tag.put(name, t));
    }

    public static <V> Optional<V> read(CompoundTag tag, String name, Codec<V> codec) {
        return tag.contains(name) ? codec.parse(NbtOps.INSTANCE, tag.get(name)).result() : Optional.empty();
    }
}
