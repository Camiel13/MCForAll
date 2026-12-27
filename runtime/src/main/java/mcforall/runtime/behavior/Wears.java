package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import mcforall.runtime.Life;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.ai.attributes.AttributeInstance;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

/**
 * A player puts something on it, such as a saddle or armor: {@code flag} is on for as long as it wears {@code item}, and shows the bones that belong to it.
 * It protects with {@code armor} and {@code tough} points. A player who sneaks with an empty hand takes it off, and it falls when the creature dies.
 */
final class Wears implements Behavior {
    private final CarriedMob mob;
    private final Names.Items item;
    private final String flag, key;
    private final double armor, tough;
    private final SoundEvent sound;
    private ItemStack worn = ItemStack.EMPTY;

    Wears(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        item = Names.items(p.json(), "item");
        flag = p.text("flag", "worn");
        key = "mcforall_wears_" + p.index();
        armor = Behaviors.clampFinite(p.number("armor", 0), 0, 0, 30);
        tough = Behaviors.clampFinite(p.number("tough", 0), 0, 0, 20);
        sound = Life.sound(p.json().get("sound"));
    }

    @Override
    public boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        if (mob.isDeadOrDying() || mob.owner() != null && !mob.owner().equals(player.getUUID())) return false;
        if (worn.isEmpty() && !stack.isEmpty() && item.has(stack)) {
            worn = stack.copyWithCount(1);
            stack.consume(1, player);
            change(1);
        } else if (!worn.isEmpty() && stack.isEmpty() && player.isShiftKeyDown()) {
            player.setItemInHand(hand, worn);
            worn = ItemStack.EMPTY;
            change(-1);
        } else return false;
        if (sound != null) mob.playSound(sound, 1f, 1f);
        return true;
    }

    private void change(int way) {
        mob.setFlag(flag, way > 0);
        add(mob.getAttribute(Attributes.ARMOR), armor * way);
        add(mob.getAttribute(Attributes.ARMOR_TOUGHNESS), tough * way);
    }

    private static void add(AttributeInstance to, double points) {
        if (to != null && points != 0) to.setBaseValue(to.getBaseValue() + points);
    }

    @Override
    public void removed(CarriedMob mob) {
        if (worn.isEmpty() || !mob.isDeadOrDying() || mob.getRemovalReason() == null || !mob.getRemovalReason().shouldDestroy() || !(mob.level() instanceof ServerLevel level)) return;
        mob.spawnAtLocation(level, worn);
        worn = ItemStack.EMPTY;
    }

    /** The game itself keeps the flag and the points. */
    @Override
    public void save(ValueOutput out) {
        if (worn.isEmpty()) return;
        //? if >=1.21.6
        out.store(key, ItemStack.CODEC, worn);
        //? else
        //~ out.put(key, worn.save(mob.registryAccess()));
        //? end
    }

    @Override
    public void load(ValueInput in) {
        //? if >=1.21.6
        worn = in.read(key, ItemStack.CODEC).orElse(ItemStack.EMPTY);
        //? else
        //~ worn = in.contains(key) ? ItemStack.parse(mob.registryAccess(), in.get(key)).orElse(ItemStack.EMPTY) : ItemStack.EMPTY;
        //? end
    }
}
