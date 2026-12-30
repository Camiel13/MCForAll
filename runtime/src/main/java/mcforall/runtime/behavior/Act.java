package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.Life;
import mcforall.runtime.Scores;
import mcforall.runtime.fx.Effects;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.phys.Vec3;

import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Something that a creature does at once, made of whatever was asked for: play a clip, an effect and a sound, set or toggle a
 * flag, change what it remembers, drop something, heal, run a command, call others, or become something else.
 */
final class Act {
    private static final int AROUND = 32;

    private final String clip, at, flag, toggle, run, variant;
    private final boolean stay, breaks;                    // breaks: its clip ends what it was busy with
    private final Identifier effect, summon, become, earn, opens;
    private final SoundEvent sound;
    private final Life.Drop drop;
    private final double heal;
    private final int count, most;
    private final boolean gone;
    private final Set<String> keep;                       // the numbers that go along when it becomes something else, or null for all
    private final Map<String, Integer> add, set;
    private final com.google.gson.JsonElement say;

    Act(Behaviors.Params p) {
        JsonObject json = p.json();
        clip = p.text("clip", null);
        stay = p.json().has("stay") && p.json().get("stay").getAsBoolean();
        breaks = p.flag("breaks", true);
        at = p.text("at", null);
        flag = p.text("flag", null);
        toggle = p.text("toggle", null);
        run = p.text("run", null);
        variant = p.text("variant", null);
        effect = id(p, "effect");
        summon = id(p, "summon");
        become = id(p, "become");
        earn = id(p, "earn");
        opens = id(p, "opens");
        sound = Life.sound(json.get("sound"));
        drop = json.has("drop") && json.get("drop").isJsonArray() ? Life.drop(json.getAsJsonArray("drop")) : null;
        heal = Behaviors.clampFinite(p.number("heal", 0), 0, 0, 1024);
        count = (int) Behaviors.clampFinite(p.number("count", 1), 1, 1, 32);
        most = (int) Behaviors.clampFinite(p.number("most", 8), 8, 1, 64);
        gone = json.has("gone") && json.get("gone").getAsBoolean();
        keep = json.has("keep") ? json.getAsJsonArray("keep").asList().stream().map(JsonElement::getAsString).collect(Collectors.toUnmodifiableSet()) : null;
        add = Scores.numbers(json, "add");
        set = Scores.numbers(json, "set");
        say = json.get("say");
    }

    private static Identifier id(Behaviors.Params p, String name) {
        String s = p.text(name, null);
        return s == null ? null : Identifier.parse(s);
    }

    /** {@code who}: the player that it is about, or null. */
    void run(CarriedMob mob, Player who) {
        if (!(mob.level() instanceof ServerLevel level) || mob.isRemoved()) return;
        if (flag != null) mob.setFlag(flag.replace("!", ""), !flag.startsWith("!"));
        if (toggle != null) mob.setFlag(toggle, !mob.flag(toggle));
        if (variant != null) mob.variant(mob.definition().variant(variant));
        set.forEach((name, n) -> mob.number(name, n, who));
        add.forEach((name, n) -> mob.number(name, (int) Math.clamp((long) mob.number(name, who) + n, -1_000_000_000L, 1_000_000_000L), who));
        Words.tell(say, who, who);
        mcforall.runtime.Advances.earn(who, earn);
        if (opens != null) mcforall.runtime.Menus.ask(who, opens);
        if (clip != null && (breaks || mob.action() == null) && mob.play(clip) && stay) mob.stay(clip);
        if (sound != null) mob.playSound(sound, 1f, 0.95f + level.getRandom().nextFloat() * 0.1f);
        if (heal > 0) mob.heal((float) heal);
        Vec3 from = at == null ? null : mob.locator(at);
        if (from == null) from = mob.getBoundingBox().getCenter();
        if (effect != null) {
            Vec3 way = at == null ? null : mob.locatorDirection(at);
            mcforall.runtime.fx.EffectDefinition d = way == null ? null : Effects.get(effect);
            if (d != null) Effects.out(level, d, from, way, null, mob, at);
            else Effects.play(level, effect, from, way == null ? new Vec3(0, 1, 0) : way, 1f, mob);
        }
        if (drop != null) mob.drop(level, drop, 0);
        if (summon != null) call(mob, level);
        if (run != null) {
            mob.looks();
            level.getServer().getCommands().performPrefixedCommand(level.getServer().createCommandSourceStack().withEntity(mob).withLevel(level)
                    .withPosition(mob.position()).withRotation(mob.getRotationVector()).withSuppressedOutput(), run);
            mob.turned();
        }
        if (become != null) mob.become(level, become, keep);
        else if (gone) mob.discard();
    }

    /** Others beside it, but never more than {@code most} of them around. */
    private void call(CarriedMob mob, ServerLevel level) {
        EntityType<?> type = Names.value(BuiltInRegistries.ENTITY_TYPE, summon, "entity");
        if (type == null) return;
        int there = level.getEntities(type, new AABB(mob.position(), mob.position()).inflate(AROUND), Entity::isAlive).size();
        for (int i = 0; i < Math.min(count, most - there); i++) {
            Entity e = type.create(level, EntitySpawnReason.MOB_SUMMONED);
            if (e == null) return;
            double a = level.getRandom().nextDouble() * Math.PI * 2, r = mob.getBbWidth() / 2 + e.getBbWidth() / 2 + 0.5;
            Vec3 spot = mob.position().add(Math.cos(a) * r, 0.1, Math.sin(a) * r);
            e.snapTo(spot.x, spot.y, spot.z, level.getRandom().nextFloat() * 360, 0);
            if (!level.noCollision(e)) e.snapTo(mob.getX(), mob.getY() + 0.1, mob.getZ(), e.getYRot(), 0);
            if (e instanceof CarriedMob m) m.owner(mob.owner());
            level.addFreshEntity(e);
        }
    }
}
