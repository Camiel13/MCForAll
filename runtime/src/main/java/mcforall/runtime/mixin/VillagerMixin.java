package mcforall.runtime.mixin;

import mcforall.runtime.behavior.Market;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.entity.npc.villager.VillagerData;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The game has just chosen what a villager sells at its level. */
@Mixin(Villager.class)
abstract class VillagerMixin {
    @Inject(method = "updateTrades", at = @At("RETURN"))
    private void mcforall$stock(CallbackInfo info) {
        Villager me = (Villager) (Object) this;
        VillagerData data = me.getVillagerData();
        //? if >=1.21.5
        Market.stock(me, data.profession().unwrapKey().map(k -> k.identifier().toString()).orElse(""), data.level());
        //? else
        //~ Market.stock(me, BuiltInRegistries.VILLAGER_PROFESSION.getKey(data.getProfession()).toString(), data.getLevel());
        //? end
    }
}
