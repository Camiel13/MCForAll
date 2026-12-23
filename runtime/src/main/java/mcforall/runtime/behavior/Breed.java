package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

import java.util.Comparator;
import java.util.EnumSet;
import java.util.List;

/**
 * Two that got {@code item} from a player find each other and have a young one, which starts at {@code young} of its size and is grown after {@code grow} seconds. The
 * flag "young" is on until then. It looks as one of its parents, and belongs to whom they belong. {@code wait}: seconds before a parent can again.
 */
final class Breed implements Behavior {
    private static final int IN_LOVE = 600, NEAR = 10;     // ticks and blocks
    private static final String FLAG = "young";

    private final CarriedMob mob;
    private final Names.Items item;
    private final int grow, wait;
    private final float young;
    private int love, rest, left;                          // ticks that it still looks for another, cannot, and grows

    Breed(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        item = Names.items(p.json(), "item");
        grow = (int) Math.round(Behaviors.clampFinite(p.number("grow", 1200), 1200, 1, 86400) * 20);
        wait = (int) Math.round(Behaviors.clampFinite(p.number("wait", 300), 300, 0, 86400) * 20);
        young = (float) Behaviors.clampFinite(p.number("young", 0.5), 0.5, 0.1, 1);
    }

    @Override
    public boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        if (stack.isEmpty() || !item.has(stack) || mob.isDeadOrDying()) return false;
        if (left > 0) left = Math.max(1, left - grow / 10);   // food makes it grow
        else if (love == 0 && rest == 0) love = IN_LOVE;
        else return false;
        stack.consume(1, player);
        hearts(left > 0 ? 2 : 7);
        return true;
    }

    private void hearts(int n) {
        if (mob.level() instanceof ServerLevel level) {
            level.sendParticles(ParticleTypes.HEART, mob.getX(), mob.getY() + mob.getBbHeight() * 0.8, mob.getZ(), n, mob.getBbWidth() / 2, mob.getBbHeight() / 4, mob.getBbWidth() / 2, 0.02);
        }
    }

    @Override
    public void tick(CarriedMob mob) {
        if (rest > 0) rest--;
        if (love > 0 && --love % 20 == 0) hearts(1);
        if (left > 0 && (--left % 20 == 0 || left < 20)) size();
    }

    private void size() {
        mob.grown(left <= 0 ? 1 : young + (1 - young) * (1 - (float) left / grow));
        mob.setFlag(FLAG, left > 0);
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.goal(3, new Meet());
    }

    /** Goes to another one that wants the same. */
    private final class Meet extends Goal {
        private CarriedMob other;
        private int path;

        Meet() {
            setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK));
        }

        @Override
        public boolean canUse() {
            if (love <= 0 || mob.busy()) return false;
            List<CarriedMob> near = mob.level().getEntitiesOfClass(CarriedMob.class, mob.getBoundingBox().inflate(NEAR), m -> m != mob && m.getType() == mob.getType() && of(m) != null && of(m).love > 0);
            other = near.stream().min(Comparator.comparingDouble(m -> m.distanceToSqr(mob))).orElse(null);
            return other != null;
        }

        @Override
        public boolean canContinueToUse() {
            return love > 0 && !mob.busy() && other.isAlive() && of(other).love > 0;
        }

        @Override
        public void start() {
            path = 0;
        }

        @Override
        public void tick() {
            mob.getLookControl().setLookAt(other, 20, 30);
            if (--path <= 0) {
                path = 10;
                mob.head(other.position(), 1);
            }
            double close = 1.2 + mob.getBbWidth();
            if (mob.distanceToSqr(other) < close * close && mob.level() instanceof ServerLevel level) born(level, other);
        }

        @Override
        public void stop() {
            mob.halt();
        }
    }

    private static Breed of(CarriedMob m) {
        return m.behavior(Breed.class);
    }

    private void born(ServerLevel level, CarriedMob other) {
        Breed partner = of(other);
        love = partner.love = 0;
        rest = wait;
        partner.rest = partner.wait;
        if (!(mob.getType().create(level, EntitySpawnReason.BREEDING) instanceof CarriedMob child)) return;
        child.snapTo((mob.getX() + other.getX()) / 2, mob.getY(), (mob.getZ() + other.getZ()) / 2, mob.getYRot(), 0);
        child.variant((level.getRandom().nextBoolean() ? mob : other).variant());
        child.size((mob.size() + other.size()) / 2);
        child.owner(mob.owner() != null ? mob.owner() : other.owner());
        if (child.owner() != null) child.setFlag("tame", true);
        Breed b = of(child);
        b.left = b.grow;
        b.size();
        level.addFreshEntity(child);
        partner.hearts(3);
        hearts(3);
    }

    @Override
    public void save(ValueOutput out) {
        out.putString("mcforall_breed", love + " " + rest + " " + left);
    }

    @Override
    public void load(ValueInput in) {
        String[] was = in.getStringOr("mcforall_breed", "").split(" ");
        if (was.length != 3) return;
        try {
            love = Integer.parseInt(was[0]);
            rest = Integer.parseInt(was[1]);
            left = Math.min(grow, Integer.parseInt(was[2]));
        } catch (NumberFormatException e) {
            mcforall.runtime.McForAll.LOGGER.warn("[MCForAll] Ignoring an age that is none: '{}'", String.join(" ", was));
        }
        if (left > 0) size();
    }
}
