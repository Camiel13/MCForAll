package mcforall.runtime.mixin;

import mcforall.runtime.EndFight;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.boss.enderdragon.EnderDragon;
import net.minecraft.world.level.dimension.end.EnderDragonFight;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.UUID;

/** A creature of a mod that comes instead of the dragon. */
@Mixin(EnderDragonFight.class)
abstract class EnderDragonFightMixin {
    @Shadow private ServerLevel level;
    @Shadow private UUID dragonUUID;

    @Redirect(method = "createNewDragon", at = @At(value = "INVOKE", target = "Lnet/minecraft/server/level/ServerLevel;addFreshEntity(Lnet/minecraft/world/entity/Entity;)Z"))
    private boolean mcforall$instead(ServerLevel level, Entity dragon) {
        return dragon instanceof EnderDragon d && EndFight.enter(level, d) || level.addFreshEntity(dragon);
    }

    @Inject(method = "tick", at = @At("HEAD"))
    private void mcforall$swap(CallbackInfo info) {
        EndFight.swap(level, dragonUUID);
    }
}
