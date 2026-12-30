package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import mcforall.runtime.CarriedMob;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

/**
 * When something happens it does an {@link Act}. {@code event}: "used" (a player uses {@code item} on it), "hurt", "kill",
 * "target" and "calm" (it gets an enemy, and has none any more), "low" (less than the share {@code below} of its health),
 * "near" and "away" (a player comes within {@code within} blocks, and the last one leaves), "spawn" (once in its life),
 * "battered" (it lost the share {@code lost} of its health in {@code during} seconds), "every" ({@code every} seconds), "day", "night", "when" (what {@code when} says becomes true), "hit" (a body hits something faster than {@code over} blocks per second, or a creature somebody with {@link Collide}),
 * and "dying" (a blow takes its last health, and it goes on). {@code steps}: others to do, of which it does one each time.
 */
final class On implements Behavior {
    private record Loss(int at, double share) {}

    private final String event, when, use, key;
    private final Names.Items item;
    private final double within, below, chance, over, lost;
    private final int every, cooldown, cost, during;
    private final Act act;
    private final List<Act> either = new ArrayList<>();    // one of these each time, and not the same twice in a row
    private int left, ready, took = -1;
    private Boolean was;
    private Player last;                                   // who was near, or who hit it last
    private final Deque<Loss> losses = new ArrayDeque<>();
    private float had = -1;                                // its health a tick ago

    On(CarriedMob mob, Behaviors.Params p) {
        event = p.text("event", "");
        when = p.text("when", null);
        use = p.text("use", null);
        key = "mcforall_on_" + p.index();
        item = Names.items(p.json(), "item");
        within = Behaviors.clampFinite(p.number("within", 8), 8, 0.5, 64);
        below = Behaviors.clampFinite(p.number("below", 0.5), 0.5, 0, 1);
        over = Behaviors.clampFinite(p.number("over", 5), 5, 0, 200);
        lost = Behaviors.clampFinite(p.number("lost", 0.1), 0.1, 0, 1);
        during = (int) Math.max(1, Math.round(Behaviors.clampFinite(p.number("during", 3), 3, 0.05, 600) * 20));
        chance = Behaviors.clampFinite(p.number("chance", 1), 1, 0, 1);
        every = Math.max(1, (int) Math.round(Behaviors.clampFinite(p.number("every", 30), 30, 0.05, 86400) * 20));
        cooldown = (int) Math.round(Behaviors.clampFinite(p.number("cooldown", 0), 0, 0, 86400) * 20);
        cost = (int) Behaviors.clampFinite(p.number("cost", 1), 1, 1, 99);
        act = new Act(p);
        if (p.json().has("steps")) for (JsonElement e : p.json().getAsJsonArray("steps")) either.add(new Act(new Behaviors.Params(e.getAsJsonObject(), either.size())));
        left = every;
    }

    private boolean may(CarriedMob mob, Player who) {
        return !mob.isDeadOrDying() && mob.tickCount >= ready && mob.holds(when, who);
    }

    private void go(CarriedMob mob, Player who) {
        if (!may(mob, who)) return;
        ready = mob.tickCount + cooldown;
        if (chance >= 1 || mob.getRandom().nextDouble() < chance) run(mob, who);
    }

    private void run(CarriedMob mob, Player who) {
        act.run(mob, who);
        if (either.isEmpty()) return;
        int next = mob.getRandom().nextInt(took < 0 ? either.size() : either.size() - 1);
        took = took >= 0 && next >= took ? next + 1 : next;
        either.get(took).run(mob, who);
    }

    @Override
    public boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        if (!event.equals("used") || !may(mob, player) || !item.none() && !item.has(stack)
                || "consume".equals(use) && stack.getCount() < cost && !player.hasInfiniteMaterials()) return false;
        if ("consume".equals(use)) stack.consume(cost, player);
        else if ("wear".equals(use)) stack.hurtAndBreak(cost, player, hand == InteractionHand.MAIN_HAND ? EquipmentSlot.MAINHAND : EquipmentSlot.OFFHAND);
        go(mob, player);
        return true;
    }

    @Override
    public void hurt(CarriedMob mob, DamageSource source, float amount) {
        if (event.equals("hurt")) go(mob, source.getEntity() instanceof Player p ? p : null);
        if (event.equals("battered")) last = source.getEntity() instanceof Player p ? p : null;
    }

    /** Once, or again after its cooldown. */
    @Override
    public boolean dying(CarriedMob mob, DamageSource source) {
        if (!event.equals("dying") || was != null && cooldown == 0 || mob.tickCount < ready) return false;
        Player who = source.getEntity() instanceof Player p ? p : null;
        if (!mob.holds(when, who) || chance < 1 && mob.getRandom().nextDouble() >= chance) return false;
        was = true;
        ready = mob.tickCount + cooldown;
        mob.setHealth(1);
        run(mob, who);
        return true;
    }

    @Override
    public void hit(CarriedMob mob, double speed) {
        if (event.equals("hit") && speed >= over) go(mob, null);
    }

    @Override
    public void killed(CarriedMob mob, LivingEntity victim) {
        if (event.equals("kill")) go(mob, victim instanceof Player p ? p : null);
    }

    @Override
    public void tick(CarriedMob mob) {
        switch (event) {
            case "every" -> {
                if (mob.isNoAi() || --left > 0) return;
                left = every;
                go(mob, null);
            }
            case "spawn" -> {
                if (was == null) go(mob, null);
                was = true;
            }
            case "target" -> turns(mob, mob.getTarget() != null, false, mob.getTarget() instanceof Player p ? p : null);
            case "calm" -> turns(mob, mob.getTarget() == null, true, null);
            case "low" -> turns(mob, mob.getHealth() < below * mob.getMaxHealth(), false, null);
            case "battered" -> battered(mob);
            case "day" -> turns(mob, day(mob), day(mob), null);
            case "night" -> turns(mob, !day(mob), !day(mob), null);
            case "near", "away" -> {
                if ((mob.tickCount + mob.getId()) % 5 != 0) return;
                Player here = null;
                for (Player p : mob.level().players()) {
                    if (!p.isSpectator() && p.isAlive() && p.distanceToSqr(mob) < within * within && (here == null || p.distanceToSqr(mob) < here.distanceToSqr(mob))) here = p;
                }
                if (here != null) last = here;
                turns(mob, event.equals("near") == (here != null), event.equals("away"), last);
            }
            case "when" -> turns(mob, mob.holds(when), false, null);
            default -> {}
        }
    }

    /** What it lost in so many seconds, whatever took it. What it gets back meanwhile does not count. */
    private void battered(CarriedMob mob) {
        float now = mob.getHealth();
        if (had > now) losses.add(new Loss(mob.tickCount, (had - now) / Math.max(1, mob.getMaxHealth())));
        had = now;
        losses.removeIf(l -> mob.tickCount - l.at() >= during);
        if (losses.isEmpty() || losses.stream().mapToDouble(Loss::share).sum() < lost - 1e-6 || !may(mob, last)) return;
        losses.clear();
        go(mob, last);
    }

    /** Do it when something becomes true. {@code first}: how it counts before the first look. */
    private void turns(CarriedMob mob, boolean now, boolean first, Player who) {
        boolean before = was == null ? first : was;
        was = now;
        if (now && !before) go(mob, who);
    }

    private static boolean day(CarriedMob mob) {
        return mcforall.runtime.Rules.day(mob.level());
    }

    @Override
    public void save(ValueOutput out) {
        if (event.equals("every")) out.putInt(key, left);
        else if (was != null) out.putInt(key, was ? 1 : 0);
    }

    @Override
    public void load(ValueInput in) {
        int v = in.getIntOr(key, -1);
        if (v < 0) return;
        if (event.equals("every")) left = Math.min(v, every);
        else was = v == 1;
    }
}
