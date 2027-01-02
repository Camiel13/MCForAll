package mcforall.runtime;

import com.google.gson.JsonObject;
import mcforall.runtime.behavior.Market;
import mcforall.runtime.fx.Effects;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.loader.api.ModContainer;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.commands.data.EntityDataAccessor;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.item.ItemStack;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * For the test lab ({@code -Dmcforall.live=folder}): a mod can change while the game runs. In that folder is, per mod, what would be in its file if it was built now. Without
 * that setting none of this does anything: a finished mod reads its own file, once.
 *
 * <p>The lab first asks the server to read everything again and to take the creatures that changed out of the world ({@link #out}), then lets the client read it, and then asks for
 * the creatures back ({@link #back}), as they were saved. So nobody ever sees one half of the old and one half of the new.
 */
public final class Live {
    private static final Path FOLDER = System.getProperty("mcforall.live") == null ? null : Path.of(System.getProperty("mcforall.live"));
    private static final int PATIENCE = 20 * 60;            // ticks after which they come back by themselves
    private static final List<Kept> KEPT = new ArrayList<>();
    private static int waited;

    /** One that is out of the world. {@code anew}: its health and speed are no longer those that it was saved with. */
    private record Kept(ServerLevel level, EntityType<?> type, UUID id, CompoundTag saved, boolean anew) {}

    private Live() {}

    public static boolean on() {
        return FOLDER != null;
    }

    /** The folder with something of a mod, such as {@code mcforall/entities}: that of its file, or what the lab has in its place. */
    public static Optional<Path> find(ModContainer mod, String name) {
        if (FOLDER == null) return mod.findPath(name);
        Path now = FOLDER.resolve(mod.getMetadata().getId());
        return Files.isDirectory(now) ? Optional.of(now.resolve(name)).filter(Files::exists) : mod.findPath(name);
    }

    /** The file that says that there is something new for a client. */
    public static Path stamp() {
        return FOLDER.resolve("stamp");
    }

    /** Reads everything again. Returns the types of entities that are not as they were. A mistake in a file leaves all as it is. */
    public static Set<EntityType<?>> read() {
        Runnable effects = Effects.read(), items = OwnItems.read(), blocks = OwnBlocks.again(), rules = Rules.read(), boards = Boards.read(), advances = Advances.read(), loot = Loot.read(), market = Market.read(), statuses = Statuses.read(), enchants = Enchants.read();
        Set<EntityType<?>> changed = CarriedTypes.again();
        effects.run();
        items.run();
        blocks.run();
        rules.run();
        Menus.read().run();
        Music.read().run();
        boards.run();
        advances.run();
        loot.run();
        market.run();
        statuses.run();
        enchants.run();
        return changed;
    }

    static void register() {
        if (FOLDER == null) return;
        mcforall.runtime.lab.Watch.register();
        mcforall.runtime.lab.Clock.register();
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (!KEPT.isEmpty() && ++waited > PATIENCE) back(server);
        });
        ServerLifecycleEvents.SERVER_STOPPING.register(Live::back);
    }

    /** Reads everything again and takes who changed out of the world. Returns how many that are. */
    static int out(MinecraftServer server) {
        back(server);
        Set<EntityType<?>> changed = read(), anew = CarriedTypes.stronger();
        waited = 0;
        for (ServerLevel level : server.getAllLevels()) {
            List<Entity> all = new ArrayList<>();
            level.getAllEntities().forEach(all::add);
            for (Entity e : all) {
                if (!(e instanceof CarriedMob m) || m.isRemoved() || !changed.contains(m.getType())) continue;
                m.ejectPassengers();
                m.stopRiding();
                KEPT.add(new Kept(level, m.getType(), m.getUUID(), new EntityDataAccessor(m).getData(), anew.contains(m.getType())));
                m.remove(Entity.RemovalReason.UNLOADED_TO_CHUNK);
            }
        }
        return KEPT.size();
    }

    /** Puts them back, and gives players the new kind of what they carry. */
    static int back(MinecraftServer server) {
        int n = 0;
        List<Kept> all = List.copyOf(KEPT);
        KEPT.clear();
        for (Kept k : all) {
            ServerLevel level = k.level();
            Entity e = k.type().create(level, EntitySpawnReason.LOAD);
            if (e == null) continue;
            e.setUUID(k.id());
            CompoundTag saved = k.saved();
            if (k.anew()) {
                saved.remove("attributes");
                saved.remove("Health");
            }
            try {
                new EntityDataAccessor(e).setData(saved);
            } catch (com.mojang.brigadier.exceptions.CommandSyntaxException wrong) {
                McForAll.LOGGER.error("[MCForAll] {} did not come back", k.type(), wrong);
                continue;
            }
            if (level.addFreshEntity(e)) n++;
        }
        for (ServerPlayer p : server.getPlayerList().getPlayers()) {
            for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                ItemStack old = p.getInventory().getItem(i);
                OwnItems.Kind k = old.isEmpty() ? null : OwnItems.kind(old);
                if (k != null && OwnItems.changed(k.id())) p.getInventory().setItem(i, OwnItems.stack(k.id(), old.getCount(), p.registryAccess()));
            }
        }
        OwnItems.settled();
        return n;
    }

    /** Whether what the game keeps with each of them when it is made (health, speed and the like) is another. */
    static boolean stronger(JsonObject before, JsonObject now) {
        return !before.get("health").equals(now.get("health")) || !before.get("speed").equals(now.get("speed"))
                || !java.util.Objects.equals(before.getAsJsonObject("life").get("attributes"), now.getAsJsonObject("life").get("attributes"));
    }
}
