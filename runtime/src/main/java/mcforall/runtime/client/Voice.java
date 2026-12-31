package mcforall.runtime.client;

import mcforall.runtime.fx.Sounds;
import net.minecraft.client.Minecraft;
import net.minecraft.client.resources.sounds.AbstractTickableSoundInstance;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundSource;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.Vec3;

/**
 * A sound in the world, that is softer from further away whatever its file is: the game does that for files of one channel only, and some of its own largest sounds have two. It goes along with who makes it. When
 * they are gone it goes on where they were: the last cry of what dies is longer than its body is there. The game itself cuts it off.
 */
final class Voice extends AbstractTickableSoundInstance {
    private final Entity of;                           // or null: it stays where it is
    private float loud, reach;                         // how loud it is from near, above 1 for what carries further, and how many blocks that is

    Voice(SoundEvent sound, SoundSource source, float volume, float pitch, Vec3 at, Entity of, long seed) {
        super(sound, source, RandomSource.create(seed));
        this.volume = volume;
        this.pitch = pitch;
        this.of = of;
        attenuation = Attenuation.NONE;
        x = at.x;
        y = at.y;
        z = at.z;
        tick();
    }

    @Override
    public float getVolume() {
        if (sound == null) return 0;
        if (reach == 0) {                                  // the game has only just picked its file
            loud = super.getVolume();
            reach = Sounds.reach(loud, sound.getAttenuationDistance());
        }
        Vec3 ear = Minecraft.getInstance().getSoundManager().getListenerTransform().position();
        return Math.min(1, loud) * Sounds.fades(Math.sqrt(ear.distanceToSqr(x, y, z)), reach);
    }

    @Override
    public boolean canPlaySound() {
        return of == null || !of.isSilent();
    }

    @Override
    public void tick() {
        if (of == null || of.isRemoved()) return;
        x = of.getX();
        y = of.getY();
        z = of.getZ();
    }
}
