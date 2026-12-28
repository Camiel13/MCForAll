package mcforall.runtime.mixin;

import mcforall.runtime.Parts;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.AABB;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.List;
import java.util.function.Predicate;

/** Searches for entities also find body parts, like those of the ender dragon: aiming, hitting and arrows use this. */
@Mixin(Level.class)
abstract class LevelMixin implements Parts.World {
    @Unique
    private Parts mcforall$all;

    @Override
    public Parts mcforall$parts() {
        return mcforall$all;
    }

    @Override
    public void mcforall$parts(Parts parts) {
        mcforall$all = parts;
    }

    @Inject(method = "getEntities(Lnet/minecraft/world/entity/Entity;Lnet/minecraft/world/phys/AABB;Ljava/util/function/Predicate;)Ljava/util/List;",
            at = @At("RETURN"))
    private void mcforall$collect(Entity except, AABB box, Predicate<? super Entity> test, CallbackInfoReturnable<List<Entity>> info) {
        Parts.collect((Level) (Object) this, except, box, test, info.getReturnValue());
    }
}
