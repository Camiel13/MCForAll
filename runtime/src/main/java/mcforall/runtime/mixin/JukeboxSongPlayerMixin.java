package mcforall.runtime.mixin;

import mcforall.runtime.Music;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.world.item.JukeboxSong;
import net.minecraft.world.item.JukeboxSongPlayer;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Music of a place is still while a jukebox plays nearby. */
@Mixin(JukeboxSongPlayer.class)
abstract class JukeboxSongPlayerMixin {
    @Shadow
    @Final
    private BlockPos blockPos;
    @Shadow
    private Holder<JukeboxSong> song;

    @Inject(method = "tick", at = @At("HEAD"))
    private void mcforall$heard(LevelAccessor level, BlockState state, CallbackInfo info) {
        if (song != null && level instanceof Level l) Music.record(l, blockPos);
    }
}
