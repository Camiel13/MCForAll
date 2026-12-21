package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.BlockPos;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.level.pathfinder.WalkNodeEvaluator;

import java.util.EnumSet;

/**
 * A player makes it theirs with {@code item}; each one works with a chance of {@code chance}. The flag "tame" is on from then.
 * It follows its owner at {@code follow} times its speed (0: it does not), appears beside them when they are far away, and with
 * {@code defend} it fights who fights them. With {@code sit}, a looping clip, the owner lets it sit and stand with an empty hand,
 * sneaking when it can also be ridden; the flag "sitting" is on while it sits.
 */
final class Tame implements Behavior {
    private static final double START = 8, CLOSE = 3.5, FAR = 24;   // blocks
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
        if (follow > 0) mob.goal(4, new Follow(mob));
        if (defend) mob.targetGoal(1, new Defend(mob));
    }

    private final class Follow extends Goal {
        private final CarriedMob mob;
        private int path;

        Follow(CarriedMob mob) {
            this.mob = mob;
            setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
        }

        private Player owner() {
            Player p = mob.owner() == null ? null : mob.level().getPlayerByUUID(mob.owner());
            return p == null || p.isSpectator() || mob.busy() ? null : p;
        }

        @Override
        public boolean canUse() {
            Player p = owner();
            return p != null && p.distanceToSqr(mob) > START * START;
        }

        @Override
        public boolean canContinueToUse() {
            Player p = owner();
            return p != null && (p.distanceToSqr(mob) > CLOSE * CLOSE || mob.flight() != null && mob.flight().airborne());
        }

        @Override
        public void start() {
            path = 0;
        }

        @Override
        public void stop() {
            mob.getNavigation().stop();
            if (mob.swim() != null) mob.swim().rest();
        }

        @Override
        public void tick() {
            Player p = owner();
            if (p == null) return;
            mob.getLookControl().setLookAt(p, 20, 30);
            if (--path > 0) return;
            path = 5;
            double d = Math.sqrt(p.distanceToSqr(mob));
            Flight f = mob.flight();
            if (f != null && (f.airborne() || d > START * 2)) {
                if (f.state() == Flight.State.GROUND) f.takeOff();
                else if (d > START) f.goTo(p.position(), 1, f.low());
                else f.land();
            } else if (d > FAR && p.onGround()) {
                beside(p);
            } else {
                mob.head(p.position(), follow);
            }
        }

        private void beside(Player p) {
            for (int i = 0; i < 10; i++) {
                BlockPos at = p.blockPosition().offset(mob.getRandom().nextInt(7) - 3, mob.getRandom().nextInt(3) - 1, mob.getRandom().nextInt(7) - 3);
                if (WalkNodeEvaluator.getPathTypeStatic(mob, at) != PathType.WALKABLE
                        || !mob.level().noCollision(mob, mob.getBoundingBox().move(at.getX() + 0.5 - mob.getX(), at.getY() - mob.getY(), at.getZ() + 0.5 - mob.getZ()))) continue;
                mob.snapTo(at.getX() + 0.5, at.getY(), at.getZ() + 0.5, mob.getYRot(), mob.getXRot());
                mob.getNavigation().stop();
                return;
            }
        }
    }

    /** Fights whoever hurt its owner, or whom its owner hits. */
    private static final class Defend extends Goal {
        private final CarriedMob mob;
        private LivingEntity enemy;

        Defend(CarriedMob mob) {
            this.mob = mob;
            setFlags(EnumSet.of(Flag.TARGET));
        }

        private boolean fits(LivingEntity e) {
            return e != null && e.isAlive() && e != mob && !mob.trusts(e) && mob.canAttack(e) && e.distanceToSqr(mob) < 32 * 32;
        }

        @Override
        public boolean canUse() {
            if (mob.owner() == null || mob.flag("sitting") || mob.isVehicle() || !mob.fights()) return false;
            Player p = mob.level().getPlayerByUUID(mob.owner());
            if (p == null) return false;
            enemy = null;
            if (p.tickCount - p.getLastHurtByMobTimestamp() < RECENT) enemy = p.getLastHurtByMob();
            if (!fits(enemy) && p.tickCount - p.getLastHurtMobTimestamp() < RECENT) enemy = p.getLastHurtMob();
            return fits(enemy);
        }

        @Override
        public boolean canContinueToUse() {
            return fits(enemy) && mob.getTarget() == enemy && !mob.isVehicle();
        }

        @Override
        public void start() {
            mob.setTarget(enemy);
        }

        @Override
        public void stop() {
            if (mob.getTarget() == enemy) mob.setTarget(null);
        }
    }
}
