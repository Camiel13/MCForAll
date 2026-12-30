package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.player.Player;

import java.util.List;

/** It has peace with some creatures: they never fight it, it never fights them, and its blows and blasts spare them. {@code LivingEntityMixin} keeps the creatures of the game to it. */
public final class Peace implements Behavior {
    private final Names.Kinds with;
    private final boolean monsters, animals, any;

    Peace(CarriedMob mob, Behaviors.Params p) {
        List<String> names = Names.strings(p.json(), "with");
        with = Names.kinds(p.json(), "with");
        monsters = names.contains("monsters");
        animals = names.contains("animals");
        any = names.contains("any");
        mob.peace(this);
    }

    public boolean with(CarriedMob mob, Entity e) {
        if (e == mob) return false;
        if (with.has(e)) return true;                      // also a thing, such as the crystal that heals it
        if (!(e instanceof LivingEntity) || e instanceof Player) return false;
        MobCategory c = e.getType().getCategory();
        return any || monsters && c == MobCategory.MONSTER || animals && c != MobCategory.MONSTER && c != MobCategory.MISC;
    }
}
