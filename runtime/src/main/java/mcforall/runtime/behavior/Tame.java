package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;

import java.util.EnumSet;

/**
 * A player makes it theirs with {@code item}; each one works with a chance of {@code chance}. The flag "tame" is on from then.
 * It follows its owner at {@code follow} times its speed (0: it does not), appears beside them when they are far away, and with
 * {@code defend} it fights who fights them. With {@code sit}, a looping clip, the owner lets it sit and stand with an empty hand,
 * sneaking when it can also be ridden; the flag "sitting" is on while it sits.
 */
final class Tame implements Behavior {
    private static final double START = 8, CLOSE = 3.5;   // blocks
    private static final int RECENT = 100;

    private final Names.Items item;
    private final double chance, follow;
    private final String sit;
    private final boolean defend;

    Tame(CarriedMob mob, Behaviors.Params p) {
        item = Names.items(p.json(), "item");
        chance = Behaviors.clampFinite(p.number("chance", 0.33), 0.33, 0, 1);
        follow = Behaviors.clampFinite(p.number("follow", 1.3), 1.3, 0, 5);
        sit = p.text("sit", null);
        defend = p.flag("defend", true);
    }

    @Override
    public boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        if (mob.owner() == null) {
            if (!item.has(stack)) return false;
            stack.consume(1, player);
            boolean yes = mob.getRandom().nextDouble() < chance;
            if (yes) {
                mob.owner(player.getUUID());
                mob.setFlag("tame", true);
                mob.setTarget(null);
                mob.getNavigation().stop();
            }
            if (mob.level() instanceof ServerLevel level) {
                level.sendParticles(yes ? ParticleTypes.HEART : ParticleTypes.SMOKE, mob.getX(), mob.getY() + mob.getBbHeight() * 0.8, mob.getZ(), 7,
                        mob.getBbWidth() / 2, mob.getBbHeight() / 4, mob.getBbWidth() / 2, 0.02);
            }
            return true;
        }
        if (sit == null || !mob.trusts(player) || !stack.isEmpty() || mob.rideable() != player.isSecondaryUseActive()) return false;
        mob.setFlag("sitting", !mob.flag("sitting"));
        return true;
    }

    @Override
    public void tick(CarriedMob mob) {
        if (sit != null) mob.rest(mob.flag("sitting") ? sit : null);
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.goal(1, new Goal() {
            {
                setFlags(EnumSet.of(Flag.MOVE, Flag.JUMP));
            }

            @Override
            public boolean canUse() {
                return mob.flag("sitting") && !mob.isInWater() && !mob.isVehicle();
            }

            @Override
            public void start() {
                mob.getNavigation().stop();
                mob.setTarget(null);
            }
        });
        if (follow > 0) mob.goal(4, new Follow(mob, () -> owner(mob), START, CLOSE, follow, true));
        if (defend) mob.targetGoal(1, new Help(mob, () -> enemy(mob)));
    }

    private static Player owner(CarriedMob mob) {
        return mob.owner() == null ? null : mob.level().getPlayerByUUID(mob.owner());
    }

    /** Whoever hurt its owner, or whom its owner hits. */
    private static LivingEntity enemy(CarriedMob mob) {
        Player p = owner(mob);
        if (p == null) return null;
        LivingEntity enemy = p.tickCount - p.getLastHurtByMobTimestamp() < RECENT ? p.getLastHurtByMob() : null;
        return Help.fits(mob, enemy) || p.tickCount - p.getLastHurtMobTimestamp() >= RECENT ? enemy : p.getLastHurtMob();
    }
}
