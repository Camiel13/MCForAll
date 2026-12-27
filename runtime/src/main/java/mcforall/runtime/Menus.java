package mcforall.runtime;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.serialization.Codec;
import com.mojang.serialization.JsonOps;
import mcforall.runtime.behavior.Names;
import mcforall.runtime.behavior.Talk;
import mcforall.runtime.behavior.Words;
import mcforall.runtime.fx.Effects;
import net.fabricmc.fabric.api.attachment.v1.AttachmentRegistry;
import net.fabricmc.fabric.api.attachment.v1.AttachmentType;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.ChatFormatting;
import net.minecraft.core.component.DataComponents;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.network.chat.Component;
import net.minecraft.network.chat.ComponentSerialization;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Container;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.SimpleMenuProvider;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.CustomData;
import net.minecraft.world.item.component.ItemLore;
import net.minecraft.world.phys.Vec3;

import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Screens of mods: {@code mod.menu} in Python. To both games it is a chest; its pictures, buttons and bars are items that nobody can take, and only the server knows what a click on one does. So
 * nothing of a client is believed, and Geyser needs to know nothing. What is behind it is a letter in the title, for Java players with the mod.
 */
public final class Menus {
    static final List<MenuType<ChestMenu>> ROWS = List.of(MenuType.GENERIC_9x1, MenuType.GENERIC_9x2, MenuType.GENERIC_9x3, MenuType.GENERIC_9x4, MenuType.GENERIC_9x5, MenuType.GENERIC_9x6);
    private static final int EVERY = 2;                    // ticks between two looks at what is shown
    private static final String NOTE = "mcforall_screen";
    private static final Map<Identifier, Kind> ALL = new LinkedHashMap<>();
    /** What players have in the screens that keep it, by the name of the screen. */
    private static final AttachmentType<Map<String, List<ItemStack>>> KEPT = AttachmentRegistry.create(Identifier.fromNamespaceAndPath("mcforall", "kept"),
            b -> b.persistent(Codec.unboundedMap(Codec.STRING, ItemStack.OPTIONAL_CODEC.listOf())).copyOnDeath());
    /** For whom a screen opens at the end of this tick, or closes for null: the game is still busy with a click when we know it. */
    private static final Map<UUID, Identifier> ASKED = new HashMap<>();

    /** A place for an item. {@code at}: which one of the chest. */
    record Place(int at, Names.Items only, boolean out) {
        boolean fits(ItemStack stack) {
            return !out && (only.none() || only.has(stack)) && !shown(stack);
        }
    }

    /** Something to look at. {@code looks}: per cell its items, from empty to full; null for nothing. {@code value}: "work", "fuel", the name of a number, or null. */
    private record Part(int[] at, List<List<String>> looks, JsonElement title, List<JsonElement> lore, String when, String value, String most, List<Rules.Rule> does, String costs, int count, boolean closes) {}

    public record Kind(Identifier id, JsonElement title, int rows, boolean keeps, boolean light, JsonElement behind, String blank, List<Place> places, List<Part> parts) {}

    private Menus() {}

    public static Set<Identifier> all() {
        return Collections.unmodifiableSet(ALL.keySet());
    }

    static Kind get(Identifier id) {
        return id == null ? null : ALL.get(id);
    }

    static Runnable read() {
        Map<Identifier, Kind> out = new LinkedHashMap<>();
        for (ModContainer mod : FabricLoader.getInstance().getAllMods()) {
            Path file = Live.find(mod, "mcforall/menus.json").orElse(null);
            if (file == null) continue;
            try (Reader in = Files.newBufferedReader(file)) {
                for (JsonElement e : JsonParser.parseReader(in).getAsJsonArray()) {
                    Kind k = kind(e.getAsJsonObject());
                    out.put(k.id, k);
                }
            } catch (Exception e) {
                throw new IllegalStateException("Cannot read the MCForAll screens of mod " + mod.getMetadata().getId(), e);
            }
        }
        return () -> {
            ALL.clear();
            ALL.putAll(out);
        };
    }

    private static Kind kind(JsonObject o) {
        String id = o.get("id").getAsString();
        List<Place> places = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("slots")) places.add(new Place(e.getAsJsonObject().get("at").getAsInt(), Names.items(e.getAsJsonObject(), "only"), e.getAsJsonObject().get("out").getAsBoolean()));
        List<Part> parts = new ArrayList<>();
        for (JsonElement e : o.getAsJsonArray("parts")) {
            JsonObject p = e.getAsJsonObject();
            List<List<String>> looks = new ArrayList<>();
            for (JsonElement cell : p.getAsJsonArray("looks")) looks.add(cell.getAsJsonArray().asList().stream().map(n -> n.isJsonNull() ? null : n.getAsString()).toList());
            List<Rules.Rule> does = new ArrayList<>();
            for (JsonElement r : p.getAsJsonArray("does")) does.add(Rules.rule("menu " + id + " " + parts.size() + " " + does.size(), r.getAsJsonObject()));
            JsonArray costs = p.get("costs").isJsonNull() ? null : p.getAsJsonArray("costs");
            parts.add(new Part(p.getAsJsonArray("at").asList().stream().mapToInt(JsonElement::getAsInt).toArray(), looks, p.get("title"), p.getAsJsonArray("lore").asList(), Deed.text(p, "when"), Deed.text(p, "value"), Deed.text(p, "most"),
                    does, costs == null ? null : costs.get(0).getAsString(), costs == null ? 0 : costs.get(1).getAsInt(), p.get("closes").getAsBoolean()));
        }
        return new Kind(Identifier.parse(id), o.get("title"), o.get("rows").getAsInt(), o.get("keeps").getAsBoolean(), o.get("light").getAsBoolean(), o.get("behind"), o.get("blank").getAsString(), places, parts);
    }

    static void register() {
        read().run();
        if (ALL.isEmpty() && !Live.on()) return;
        ServerTickEvents.END_SERVER_TICK.register(Menus::open);
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> ASKED.clear());
    }

    /** Opens a screen of a mod for a player, a moment later. With null it closes the one that is open. */
    public static void ask(Player who, Identifier id) {
        if (who instanceof ServerPlayer p && (id != null || !ASKED.containsKey(p.getUUID()))) ASKED.put(p.getUUID(), id);
    }

    private static void open(MinecraftServer server) {
        if (ASKED.isEmpty()) return;
        Map<UUID, Identifier> now = new LinkedHashMap<>(ASKED);
        ASKED.clear();
        now.forEach((who, id) -> {
            ServerPlayer p = server.getPlayerList().getPlayer(who);
            if (p == null || p.isDeadOrDying()) return;
            Kind k = ALL.get(id);
            if (id != null && k == null) {
                McForAll.LOGGER.error("[MCForAll] There is no screen {}; there are: {}", id, ALL.keySet());
                return;
            }
            // from one screen of a machine to another, it is still about that machine
            Store store = k != null && p.containerMenu instanceof Panel old && old.store != null && (k.places.isEmpty() || k == old.store.screen()) ? old.store : null;
            if (k == null) p.closeContainer();
            else show(p, k, store);
        });
    }

    static void show(ServerPlayer p, Kind k, Store store) {
        Component name = Words.of(k.title, p);
        // Who has no such letter would see a box with a number
        Component title = Effects.plays(p) ? Component.empty().append(ComponentSerialization.CODEC.parse(JsonOps.INSTANCE, k.behind).getOrThrow()).append(k.light ? name.copy().withStyle(ChatFormatting.WHITE) : name) : name;
        p.openMenu(new SimpleMenuProvider((id, inventory, who) -> new Panel(id, inventory, k, p, store), title));
    }

    /** Whether this is a picture of a screen, that nobody may have. */
    private static boolean shown(ItemStack stack) {
        CustomData data = stack.get(DataComponents.CUSTOM_DATA);
        return data != null && data.copyTag().contains(NOTE);
    }

    /** One player before a screen. */
    static final class Panel extends AbstractContainerMenu {
        private final Kind kind;
        private final ServerPlayer who;
        final Store store;                                  // the block that it belongs to, or null
        private final Container things;                    // what lies in its places
        private final SimpleContainer shown;
        private final Part[] now;
        private final Map<String, ItemStack> ready = new HashMap<>();
        private final boolean fills;
        private int age;

        Panel(int id, Inventory inventory, Kind kind, ServerPlayer who, Store store) {
            super(ROWS.get(kind.rows - 1), id);
            this.kind = kind;
            this.who = who;
            this.store = store;
            things = store != null && !kind.places.isEmpty() ? store : kept();
            shown = new SimpleContainer(kind.rows * 9);
            now = new Part[kind.rows * 9];
            fills = OwnBlocks.bedrock(who.getUUID());
            Map<Integer, Integer> places = new HashMap<>();
            for (int i = 0; i < kind.places.size(); i++) places.put(kind.places.get(i).at, i);
            for (int i = 0; i < kind.rows * 9; i++) {
                int x = 8 + i % 9 * 18, y = 18 + i / 9 * 18;
                Integer n = places.get(i);
                addSlot(n == null ? new Shown(shown, i, x, y) : new Own(things, n, x, y, kind.places.get(n)));
            }
            for (int i = 9; i < 36; i++) addSlot(new Slot(inventory, i, 8 + i % 9 * 18, 31 + kind.rows * 18 + (i / 9 - 1) * 18));
            for (int i = 0; i < 9; i++) addSlot(new Slot(inventory, i, 8 + i * 18, 89 + kind.rows * 18));
            look();
        }

        private Container kept() {
            SimpleContainer own = new SimpleContainer(kind.places.size()) {
                @Override
                public void setChanged() {
                    super.setChanged();
                    if (kind.keeps) keep(this);
                }
            };
            if (kind.keeps) {
                Map<String, List<ItemStack>> all = who.getAttached(KEPT);
                List<ItemStack> was = all == null ? List.of() : all.getOrDefault(kind.id.toString(), List.of());
                for (int i = 0; i < was.size(); i++) {
                    if (i < own.getContainerSize()) own.getItems().set(i, was.get(i).copy());
                    else if (!was.get(i).isEmpty()) {              // it had more places before
                        ServerPlayer p = who;
                        ItemStack stack = was.get(i).copy();
                        p.getInventory().add(stack);               // as much as fits
                        if (!stack.isEmpty()) p.drop(stack, false);
                    }
                }
            }
            return own;
        }

        private void keep(SimpleContainer own) {
            Map<String, List<ItemStack>> all = new HashMap<>(who.getAttached(KEPT) == null ? Map.of() : who.getAttached(KEPT));
            all.put(kind.id.toString(), own.getItems().stream().map(ItemStack::copy).toList());
            who.setAttached(KEPT, Map.copyOf(all));
        }

        @Override
        public void broadcastChanges() {
            if (++age % EVERY == 0) look();
            super.broadcastChanges();
        }

        /** Puts there what is to be seen now. */
        private void look() {
            MinecraftServer server = who.level().getServer();
            java.util.Arrays.fill(now, null);
            ItemStack[] all = new ItemStack[now.length];
            for (Part p : kind.parts) {
                if (!Scores.holds(server, p.when, who)) continue;
                for (int i = 0; i < p.at.length; i++) {
                    int at = p.at[i];
                    if (now[at] != null) continue;
                    now[at] = p;
                    List<String> looks = p.looks.get(i);
                    String look = looks.get(p.value == null ? 0 : step(p, server, looks.size() - 1));
                    if (look != null) all[at] = item(look, p);
                }
            }
            for (int i = 0; i < all.length; i++) {
                if (!(slots.get(i) instanceof Shown)) continue;
                ItemStack to = all[i] != null ? all[i] : fills ? item(kind.blank, null) : ItemStack.EMPTY;
                if (!ItemStack.matches(shown.getItem(i), to)) shown.setItem(i, to);
            }
        }

        /** A little is never nothing, and almost full is not full. */
        private int step(Part p, MinecraftServer server, int last) {
            double share = switch (p.value) {
                case "work" -> store == null ? 0 : store.worked();
                case "fuel" -> store == null ? 0 : store.burning();
                default -> {
                    int most = Character.isDigit(p.most.charAt(0)) ? Integer.parseInt(p.most) : Scores.get(server, p.most, who);
                    yield most <= 0 ? 0 : (double) Scores.get(server, p.value, who) / most;
                }
            };
            return share <= 0 ? 0 : share >= 1 ? last : Math.clamp((int) (share * last), 1, last - 1);
        }

        private ItemStack item(String name, Part p) {
            ItemStack out = ready.computeIfAbsent(name, n -> {
                ItemStack made = Talk.stack(n, 1, who);
                CustomData data = made.get(DataComponents.CUSTOM_DATA);
                CompoundTag note = data == null ? new CompoundTag() : data.copyTag();
                note.putBoolean(NOTE, true);
                made.set(DataComponents.CUSTOM_DATA, CustomData.of(note));
                return made;
            }).copy();
            if (p == null || p.title == null || p.title.isJsonNull()) {
                //? if >=1.21.5
                out.set(DataComponents.TOOLTIP_DISPLAY, new net.minecraft.world.item.component.TooltipDisplay(true, new java.util.LinkedHashSet<>()));
                //? else
                //~ out.set(DataComponents.HIDE_TOOLTIP, net.minecraft.util.Unit.INSTANCE);
                //? end
                return out;
            }
            out.set(DataComponents.ITEM_NAME, Words.of(p.title, who));
            out.set(DataComponents.LORE, new ItemLore(p.lore.stream().map(l -> (Component) Words.of(l, who).withStyle(s -> s.withItalic(false).withColor(ChatFormatting.GRAY))).toList()));
            return out;
        }

        @Override
        public void clicked(int slot, int button, ContainerInput how, Player p) {
            if (slot < 0 || slot >= now.length || !(slots.get(slot) instanceof Shown)) {
                super.clicked(slot, button, how, p);
                return;
            }
            if (now[slot] != null && (how == ContainerInput.PICKUP || how == ContainerInput.QUICK_MOVE)) push(now[slot]);
            look();
            sendAllDataToRemote();                          // the client has taken it already, as it thinks
        }

        private void push(Part part) {
            if (part.does.isEmpty() && !part.closes || who.isSpectator() || !Scores.holds(who.level().getServer(), part.when, who)) return;
            if (part.costs != null && !Talk.has(who, part.costs, part.count)) return;
            Vec3 at = store == null ? who.position() : Vec3.atCenterOf(store.getBlockPos());
            Runnable pay = () -> {
                if (part.costs != null && !who.hasInfiniteMaterials()) Talk.take(who, part.costs, part.count);
            };
            if (part.does.isEmpty()) pay.run();
            else if (!Rules.clicked(part.does, who, at, pay)) return;
            if (part.closes) ask(who, null);
        }

        @Override
        public ItemStack quickMoveStack(Player p, int index) {
            Slot from = slots.get(index);
            if (from instanceof Shown || !from.hasItem()) return ItemStack.EMPTY;
            ItemStack stack = from.getItem(), before = stack.copy();
            if (index < now.length) {
                if (!moveItemStackTo(stack, now.length, slots.size(), true)) return ItemStack.EMPTY;
            } else {
                for (int pass = 0; pass < 2; pass++)       // first where only some things go, such as fuel
                    for (int i = 0; i < now.length && !stack.isEmpty(); i++)
                        if (slots.get(i) instanceof Own own && own.place.only.none() == (pass == 1) && own.place.fits(stack)) moveItemStackTo(stack, i, i + 1, false);
                if (stack.getCount() == before.getCount()) return ItemStack.EMPTY;
            }
            if (stack.isEmpty()) from.setByPlayer(ItemStack.EMPTY);
            else from.setChanged();
            return ItemStack.EMPTY;                          // all of it went in one go
        }

        @Override
        public boolean stillValid(Player p) {
            return store == null || store.stillValid(p);
        }

        @Override
        public void removed(Player p) {
            super.removed(p);
            if (things != store && !kind.keeps) clearContainer(p, things);
        }
    }

    /** A place that somebody can use. */
    private static final class Own extends Slot {
        private final Place place;

        Own(Container of, int n, int x, int y, Place place) {
            super(of, n, x, y);
            this.place = place;
        }

        @Override
        public boolean mayPlace(ItemStack stack) {
            return place.fits(stack);
        }
    }

    /** A place with something to look at. */
    private static final class Shown extends Slot {
        Shown(Container of, int n, int x, int y) {
            super(of, n, x, y);
        }

        @Override
        public boolean mayPlace(ItemStack stack) {
            return false;
        }

        @Override
        public boolean mayPickup(Player p) {
            return false;
        }
    }
}
