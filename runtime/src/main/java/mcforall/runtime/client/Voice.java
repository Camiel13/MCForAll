package mcforall.runtime.client;

import net.minecraft.client.resources.sounds.AbstractTickableSoundInstance;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.Entity;

/** A sound that goes along with who makes it. When they are gone it goes on where they were: the last cry of what dies is longer than its body is there. The game itself cuts it off. */
final class Voice extends AbstractTickableSoundInstance {
    private final Entity of;

    Voice(SoundEvent sound, SoundSource source, float volume, float pitch, Entity of, long seed) {
        super(sound, source, RandomSource.create(seed));
        this.volume = volume;
        this.pitch = pitch;
        this.of = of;
        tick();
    }

    @Override
    public boolean canPlaySound() {
        return !of.isSilent();
    }

    @Override
    public void tick() {
        if (of.isRemoved()) return;
        x = (float) of.getX();
        y = (float) of.getY();
        z = (float) of.getZ();
    }
}
