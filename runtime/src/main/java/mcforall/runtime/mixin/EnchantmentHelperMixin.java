package mcforall.runtime.mixin;

import mcforall.runtime.OwnItems;
import net.minecraft.core.Holder;
import net.minecraft.util.RandomSource;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.enchantment.Enchantment;
import net.minecraft.world.item.enchantment.EnchantmentHelper;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

import java.util.stream.Stream;

/** How well an enchanting table works on an item of ours. Later versions have a component for it. */
@Mixin(EnchantmentHelper.class)
abstract class EnchantmentHelperMixin {
    //? if <1.21.3
    //~ private static int mcforall$value(Item item, ItemStack stack) {
    //~     OwnItems.Kind k = OwnItems.kind(stack);
    //~     return k != null && mcforall.runtime.Enchants.takes(k) ? 14 : item.getEnchantmentValue();
    //~ }
    //~
    //~ @Redirect(method = "getEnchantmentCost", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/item/Item;getEnchantmentValue()I"))
    //~ private static int mcforall$cost(Item item, RandomSource random, int slot, int shelves, ItemStack stack) {
    //~     return mcforall$value(item, stack);
    //~ }
    //~
    //~ @Redirect(method = "selectEnchantment", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/item/Item;getEnchantmentValue()I"))
    //~ private static int mcforall$select(Item item, RandomSource random, ItemStack stack, int cost, Stream<Holder<Enchantment>> from) {
    //~     return mcforall$value(item, stack);
    //~ }
    //? end
}
