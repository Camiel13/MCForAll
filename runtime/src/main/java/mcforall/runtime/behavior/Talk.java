package mcforall.runtime.behavior;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import mcforall.runtime.CarriedMob;
import mcforall.runtime.OwnItems;
import net.minecraft.core.RegistryAccess;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.MutableComponent;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * A conversation: pages of text, each with choices for the player who uses it. A choice does an {@link Act}, may cost something, and goes to another page, to the
 * shop of {@link Trade}, or ends it. It stands still and looks at who it talks to. {@link TalkScreen} shows a page.
 */
public final class Talk implements Behavior {
    private static final double FAR = 8;                   // blocks
    private static final int WAITS = 20 * 60;              // ticks that it stands still for an answer
    private static final Map<UUID, Open> OPEN = new HashMap<>();   // only on the server thread
    private static int tokens;

    private record Page(JsonElement text, List<Choice> choices) {}

    private record Choice(JsonElement label, String to, boolean shop, String when, String item, int cost, Act act) {}

    /** What a player sees now. {@code token}: an answer to an older page does not count. */
    private record Open(Talk talk, String page, int token, List<Choice> choices) {}

    private final CarriedMob mob;
    private final Map<String, Page> pages = new LinkedHashMap<>();
    private final Names.Items item;
    private final String when, first;
    private final JsonElement title;
    private UUID listener;
    private int until;

    Talk(CarriedMob mob, Behaviors.Params p) {
        this.mob = mob;
        JsonObject json = p.json();
        item = Names.items(json, "item");
        when = p.text("when", null);
        title = json.get("title");
        List<Choice> all = new ArrayList<>();
        for (JsonElement e : json.getAsJsonArray("steps")) {
            JsonObject c = e.getAsJsonObject();
            Behaviors.Params q = new Behaviors.Params(c, 0);
            boolean pays = "consume".equals(q.text("use", null)) && c.has("item") && !c.getAsJsonArray("item").isEmpty();
            all.add(new Choice(c.get("label"), q.text("to", null), q.flag("shop", false), q.text("when", null), pays ? c.getAsJsonArray("item").get(0).getAsString() : null,
                    (int) q.number("cost", 1), new Act(q)));
        }
        for (JsonElement e : json.getAsJsonArray("pages")) {
            JsonObject o = e.getAsJsonObject();
            List<Choice> choices = new ArrayList<>();
            o.getAsJsonArray("choices").forEach(i -> choices.add(all.get(i.getAsInt())));
            pages.put(o.get("name").getAsString(), new Page(o.get("text"), choices));
        }
        first = pages.keySet().iterator().next();
    }

    /** Whether one of its choices opens the shop. */
    boolean sells() {
        return pages.values().stream().anyMatch(p -> p.choices.stream().anyMatch(Choice::shop));
    }

    @Override
    public boolean used(CarriedMob mob, Player player, InteractionHand hand, ItemStack stack) {
        if (!(player instanceof ServerPlayer p) || mob.isDeadOrDying() || mob.getTarget() == player || !mob.holds(when, player) || !item.none() && !item.has(stack)) return false;
        open(p, first);
        return true;
    }

    /** Open a page for a player who did not click: null for the first one of the conversation that fits, "shop" for the shop. False when there is none. */
    public static boolean open(CarriedMob mob, ServerPlayer p, String name) {
        Trade shop = mob.behavior(Trade.class);
        if ("shop".equals(name) && shop != null) {
            shop.open(p);
            return true;
        }
        List<Talk> all = mob.behaviors(Talk.class).stream().filter(t -> name == null || t.pages.containsKey(name)).toList();
        // A page that is asked for by name comes anyhow, but first from the conversation that it would have now
        Talk talk = all.stream().filter(t -> mob.holds(t.when, p)).findFirst().orElse(name == null || all.isEmpty() ? null : all.getFirst());
        if (talk == null) return false;
        talk.open(p, name == null ? talk.first : name);
        return true;
    }

    /** The world is gone, and with it everybody who was talking. */
    public static void end() {
        OPEN.clear();
    }

    private void open(ServerPlayer p, String name) {
        Page page = pages.get(name);
        if (page == null) return;
        List<Choice> choices = page.choices.stream().filter(c -> mob.holds(c.when, p)).toList();
        Open open = new Open(this, name, ++tokens, choices);
        OPEN.values().removeIf(o -> o.talk.mob.isRemoved());
        OPEN.put(p.getUUID(), open);
        listener = p.getUUID();
        until = mob.tickCount + WAITS;
        TalkScreen.open(p, title == null || title.isJsonNull() ? mob.getDisplayName() : Words.of(title, p), Words.of(page.text, p), choices.stream().map(c -> label(c, p)).toList(), open.token);
    }

    private Component label(Choice c, ServerPlayer p) {
        MutableComponent out = Words.of(c.label, p);
        if (c.item != null) out.append(" (" + c.cost + " ").append(stack(c.item, 1, p).getHoverName()).append(")");
        return out;
    }

    public static ItemStack stack(String id, int count, ServerPlayer p) {
        return stack(id, count, p.registryAccess());
    }

    static ItemStack stack(String id, int count, RegistryAccess all) {
        Identifier name = Identifier.parse(id);
        if (OwnItems.all().containsKey(name)) return OwnItems.stack(name, count, all);
        var item = Names.value(BuiltInRegistries.ITEM, name, "item");
        return item == null ? ItemStack.EMPTY : new ItemStack(item, count);
    }

    /** A player chose one: the first is 0. Whatever a client sends, it only gets what it can choose now. False when there was nothing to choose. */
    public static boolean chosen(ServerPlayer p, int token, int number) {
        Open o = OPEN.get(p.getUUID());
        if (o == null || token >= 0 && token != o.token) return false;
        CarriedMob mob = o.talk.mob;
        if (mob.isRemoved() || mob.isDeadOrDying() || mob.level() != p.level() || mob.distanceToSqr(p) > FAR * FAR || p.isSpectator() || number < 0 || number >= o.choices.size()) return false;
        OPEN.remove(p.getUUID());
        Choice c = o.choices.get(number);
        o.talk.listener = null;
        if (!mob.holds(c.when, p)) return false;
        if (c.item != null && !pay(p, c)) {
            o.talk.open(p, o.page);
            return false;
        }
        c.act.run(mob, p);
        if (mob.isRemoved()) return true;
        Trade shop = c.shop ? mob.behavior(Trade.class) : null;
        if (shop != null) shop.open(p);
        else if (c.to != null) o.talk.open(p, c.to);
        return true;
    }

    private static boolean pay(ServerPlayer p, Choice c) {
        if (p.hasInfiniteMaterials()) return true;
        List<ItemStack> has = having(p, c.item);
        if (has.stream().mapToInt(ItemStack::getCount).sum() < c.cost) return false;
        less(has, c.cost);
        return true;
    }

    /** Take so many of an item away from somebody, or as many as there are. 0: all of them. */
    public static void take(ServerPlayer p, String id, int count) {
        less(having(p, id), count == 0 ? Integer.MAX_VALUE : count);
    }

    /** Whether somebody has so many of an item, or needs none. */
    public static boolean has(ServerPlayer p, String id, int count) {
        return p.hasInfiniteMaterials() || having(p, id).stream().mapToInt(ItemStack::getCount).sum() >= count;
    }

    private static List<ItemStack> having(ServerPlayer p, String id) {
        ItemStack asked = stack(id, 1, p);
        OwnItems.Kind own = OwnItems.kind(asked);
        Inventory all = p.getInventory();
        List<ItemStack> has = new ArrayList<>();
        for (int i = 0; i < all.getContainerSize(); i++) {
            ItemStack s = all.getItem(i);
            if (!s.isEmpty() && s.is(asked.getItem()) && OwnItems.kind(s) == own) has.add(s);
        }
        return has;
    }

    private static void less(List<ItemStack> has, int count) {
        int left = count;
        for (ItemStack s : has) {
            int n = Math.min(left, s.getCount());
            s.shrink(n);
            left -= n;
        }
    }

    /** The player that waits for an answer, or null when they went away. */
    private ServerPlayer listener() {
        if (listener == null) return null;
        if (mob.tickCount < until && mob.level().getPlayerByUUID(listener) instanceof ServerPlayer p && p.distanceToSqr(mob) < FAR * FAR) return p;
        listener = null;
        return null;
    }

    @Override
    public void attach(CarriedMob mob) {
        mob.goal(1, new Goal() {
            {
                setFlags(EnumSet.of(Flag.MOVE, Flag.LOOK, Flag.JUMP));
            }

            @Override
            public boolean canUse() {
                return mob.getTarget() == null && !mob.isVehicle() && listener() != null;
            }

            @Override
            public void start() {
                mob.halt();
            }

            @Override
            public void tick() {
                ServerPlayer p = listener();
                if (p != null) mob.getLookControl().setLookAt(p, 20, 30);
            }
        });
    }
}
