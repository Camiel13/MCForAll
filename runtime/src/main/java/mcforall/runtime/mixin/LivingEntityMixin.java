package mcforall.runtime.mixin;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Statuses;
import mcforall.runtime.behavior.Might;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.LivingEntity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** What takes away all effects of the game, such as milk, takes away ours. Who has peace with one of our creatures does not fight it. And what one of ours
 * hits with goes through armor as far as its might says. */
@Mixin(LivingEntity.class)
abstract class LivingEntityMixin {
    @Unique
    private float mcforall$blow;

    @Inject(method = "removeAllEffects", at = @At("RETURN"), cancellable = true)
    private void mcforall$cleared(CallbackInfoReturnable<Boolean> info) {
        LivingEntity me = (LivingEntity) (Object) this;
        if (!me.level().isClientSide() && Statuses.clear(me)) info.setReturnValue(true);
    }

    @Inject(method = "canAttack(Lnet/minecraft/world/entity/LivingEntity;)Z", at = @At("HEAD"), cancellable = true)
    private void mcforall$peace(LivingEntity target, CallbackInfoReturnable<Boolean> info) {
        if (target instanceof CarriedMob m && m.peace((LivingEntity) (Object) this)) info.setReturnValue(false);
    }

    @Inject(method = {"getDamageAfterArmorAbsorb", "getDamageAfterMagicAbsorb"}, at = @At("HEAD"))
    private void mcforall$comes(DamageSource source, float blow, CallbackInfoReturnable<Float> info) {
        mcforall$blow = blow;
    }

    @Inject(method = "getDamageAfterArmorAbsorb", at = @At("RETURN"), cancellable = true)
    private void mcforall$armor(DamageSource source, float changed, CallbackInfoReturnable<Float> info) {
        Might m = Might.of(source);
        if (m != null) info.setReturnValue(m.through(mcforall$blow, info.getReturnValueF()));
    }

    @Inject(method = "getDamageAfterMagicAbsorb", at = @At("RETURN"), cancellable = true)
    private void mcforall$magic(DamageSource source, float changed, CallbackInfoReturnable<Float> info) {
        Might m = Might.of(source);
        LivingEntity me = (LivingEntity) (Object) this;
        Might threw = m == null ? Might.threw(source, me) : null;
        if (m != null) info.setReturnValue(m.atMost(me, m.through(mcforall$blow, info.getReturnValueF()), false));
        else if (threw != null) info.setReturnValue(threw.atMost(me, info.getReturnValueF(), true));
    }
}
