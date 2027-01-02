package mcforall.runtime.lab;

import com.google.gson.JsonArray;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import com.mojang.authlib.GameProfile;
import io.netty.channel.ChannelFutureListener;
import io.netty.channel.embedded.EmbeddedChannel;
import mcforall.runtime.BodyPart;
import mcforall.runtime.StatusPayload;
import mcforall.runtime.fx.EffectDefinition;
import mcforall.runtime.fx.EffectFromPayload;
import mcforall.runtime.fx.EffectPayload;
import mcforall.runtime.fx.Effects;
import mcforall.runtime.fx.FogPayload;
import net.fabricmc.fabric.api.event.player.UseEntityCallback;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.core.BlockPos;
import net.minecraft.core.UUIDUtil;
import net.minecraft.network.DisconnectionDetails;
import net.minecraft.network.PacketListener;
import net.minecraft.network.ProtocolInfo;
import net.minecraft.network.chat.Component;
import net.minecraft.network.protocol.BundlePacket;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.PacketFlow;
import net.minecraft.network.protocol.common.ClientboundCustomPayloadPacket;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;
import net.minecraft.network.protocol.game.ClientboundBossEventPacket;
import net.minecraft.network.protocol.game.ClientboundChunkBatchFinishedPacket;
import net.minecraft.network.protocol.game.ClientboundContainerClosePacket;
import net.minecraft.network.protocol.game.ClientboundOpenScreenPacket;
import net.minecraft.network.protocol.game.ClientboundPlayerPositionPacket;
import net.minecraft.network.protocol.game.ClientboundResetScorePacket;
import net.minecraft.network.protocol.game.ClientboundSetDisplayObjectivePacket;
import net.minecraft.network.protocol.game.ClientboundSetObjectivePacket;
import net.minecraft.network.protocol.game.ClientboundSetScorePacket;
import net.minecraft.network.protocol.game.ClientboundSystemChatPacket;
import net.minecraft.network.protocol.game.ServerboundAcceptTeleportationPacket;
import net.minecraft.network.protocol.game.ServerboundChunkBatchReceivedPacket;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ClientInformation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.CommonListenerCookie;
import net.minecraft.world.BossEvent;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.entity.projectile.ProjectileUtil;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.LightLayer;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.ScoreAccess;
import net.minecraft.world.scores.ScoreHolder;
import net.minecraft.world.scores.Scoreboard;
import net.minecraft.world.scores.criteria.ObjectiveCriteria;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * For the test lab: a player without a game of their own. To the server it is one like any other, with the mod: it stands in the list of players, has hands, a bag and health, opens screens and
 * hears what is sent to it. What its mouse and keys do comes from the lab ({@code /mcfa guest}), and {@link #view} tells what it knows, as the client of the lab does.
 *
 * <p>Nothing is drawn, so it cannot say how something looks. It does not ride or walk by itself either: for that somebody has to play.
 */
public final class Guest extends ServerPlayer {
    private static final double SEES = 96;                 // blocks
    private static final int AGAIN = 4;                    // ticks between two uses while the button is down
    private static Guest here;

    private final Map<UUID, JsonArray> bars = new LinkedHashMap<>();
    private final Deque<String> chat = new ArrayDeque<>();
    private final Deque<Runnable> answers = new ArrayDeque<>();      // what a client would send back, in the next tick
    private final List<long[]> effects = new ArrayList<>();          // until which tick each of them lasts
    private final Deque<String> played = new ArrayDeque<>();
    private final Scoreboard lists = new Scoreboard();     // those that somebody told it of, like a client has them
    private JsonArray statuses = new JsonArray();
    private int said, started, again, deaths;
    private boolean uses, hits, fog;
    private String title = "";
    private Page page;
    private BlockPos digs;
    private float dug;

    /** A page of a conversation that is open. */
    private record Page(List<String> choices, int token) {}

    private Guest(MinecraftServer server, ServerLevel level, GameProfile who) {
        super(server, level, who, ClientInformation.createDefault());
    }

    /** Whether this player's game knows a kind of message of ours. */
    public static boolean hears(ServerPlayer p, CustomPacketPayload.Type<?> type) {
        return p instanceof Guest || ServerPlayNetworking.canSend(p, type);
    }

    public static Guest here() {
        return here;
    }

    public static void join(MinecraftServer server, String name) {
        leave();
        Wire wire = new Wire();
        GameProfile who = new GameProfile(UUIDUtil.createOfflinePlayerUUID(name), name);
        Guest g = new Guest(server, server.overworld(), who);
        wire.guest = g;
        here = g;
        server.getPlayerList().placeNewPlayer(wire, g, CommonListenerCookie.createInitial(who, false));
        //? if >=1.21.11
        new Ears(server, wire, g, CommonListenerCookie.createInitial(who, false));
        //? end
        //? if >=1.21.4
        g.ready();
        //? end
    }

    //? if >=1.21.4
    /** Until somebody's game says that it is ready, nothing can hurt them and they can do nothing: after they come, after they die and in another world. */
    private void ready() {
        connection.handleAcceptPlayerLoad(new net.minecraft.network.protocol.game.ServerboundPlayerLoadedPacket());
    }
    //? end

    public static void leave() {
        Guest g = here;
        here = null;
        if (g != null && !g.hasDisconnected()) g.connection.onDisconnect(new DisconnectionDetails(Component.literal("the lab is done")));
    }

    // ---- what it does ----

    @Override
    public void tick() {
        work();
        List<Runnable> now = List.copyOf(answers);
        answers.clear();
        now.forEach(Runnable::run);
        connection.resetPosition();
        ((ServerLevel) level()).getChunkSource().move(this);
        if (isDeadOrDying()) again();
        super.tick();
        doTick();
        if (uses && !isUsingItem() && --again <= 0) use();
        if (hits) dig();
    }

    //? if >=1.21.5
    @Override
    public boolean isClientAuthoritative() {
        return false;
    }
    //? end

    @Override
    public int requestedViewDistance() {
        return 8;
    }

    @Override
    public void die(DamageSource source) {
        deaths++;
        super.die(source);
    }

    /** Back on its feet, where it is: somebody who plays would press the button for that. */
    private void again() {
        dead = false;
        deathTime = 0;
        setHealth(getMaxHealth());
        clearFire();
        removeAllEffects();
        setPose(net.minecraft.world.entity.Pose.STANDING);
        //? if >=1.21.4
        ready();
        //? end
    }

    /** One of its buttons: 1 hits, 3 uses. */
    public void button(int button, boolean down) {
        if (button == 3) {
            if (down && !uses) use();
            uses = down;
            if (!down && isUsingItem()) connection.handlePlayerAction(new ServerboundPlayerActionPacket(ServerboundPlayerActionPacket.Action.RELEASE_USE_ITEM, BlockPos.ZERO, net.minecraft.core.Direction.DOWN));
            return;
        }
        if (down && !hits) hit();
        hits = down;
        if (!down) drop();
    }

    public void sneak(boolean on) {
        setShiftKeyDown(on);
        //? if >=1.21.3
        setLastClientInput(new Input(false, false, false, false, false, on, false));
        //? end
    }

    /** What is before its eyes: somebody, a block, or a miss. */
    private HitResult aim() {
        HitResult block = pick(blockInteractionRange(), 1, false);
        Vec3 eye = getEyePosition(), to = eye.add(getViewVector(1).scale(entityInteractionRange()));
        double far = block.getType() == HitResult.Type.MISS ? entityInteractionRange() : Math.min(entityInteractionRange(), block.getLocation().distanceTo(eye));
        AABB room = getBoundingBox().expandTowards(getViewVector(1).scale(entityInteractionRange())).inflate(1);
        EntityHitResult who = ProjectileUtil.getEntityHitResult(this, eye, to, room, e -> !e.isSpectator() && e.isPickable(), far * far);
        return who != null ? who : block;
    }

    private void use() {
        again = AGAIN;
        HitResult at = aim();
        for (InteractionHand hand : InteractionHand.values()) {
            ItemStack stack = getItemInHand(hand);
            if (at instanceof EntityHitResult on) {
                Entity e = on.getEntity();
                InteractionResult done = UseEntityCallback.EVENT.invoker().interact(this, level(), hand, e, on);
                if (done == InteractionResult.PASS) done = UseEntityCallback.EVENT.invoker().interact(this, level(), hand, e, null);
                //? if >=26.1
                if (done == InteractionResult.PASS) done = interactOn(e, hand, on.getLocation().subtract(e.position()));
                //? else
                //~ if (done == InteractionResult.PASS) done = interactOn(e, hand);
                //? end
                if (done.consumesAction()) {
                    wave(hand);
                    return;
                }
            } else if (at instanceof BlockHitResult block && block.getType() == HitResult.Type.BLOCK) {
                InteractionResult done = gameMode.useItemOn(this, level(), stack, hand, block);
                if (done.consumesAction()) wave(hand);
                if (done.consumesAction() || done == InteractionResult.FAIL) return;
            }
            if (!stack.isEmpty() && gameMode.useItem(this, level(), stack, hand).consumesAction()) return;
        }
    }

    private void wave(InteractionHand hand) {
        //? if >=26.3
        //~ swing(hand, net.minecraft.world.item.component.SwingAnimation.DEFAULT, true);
        //? else
        swing(hand, true);
        //? end
    }

    private void hit() {
        HitResult at = aim();
        if (at instanceof EntityHitResult on) attack(on.getEntity());
        else if (at instanceof BlockHitResult block && block.getType() == HitResult.Type.BLOCK) {
            digs = block.getBlockPos();
            dug = 0;
            act(ServerboundPlayerActionPacket.Action.START_DESTROY_BLOCK, block.getDirection());
        }
        wave(InteractionHand.MAIN_HAND);
    }

    /** Goes on with the block that it is breaking, and with the next one after it. */
    private void dig() {
        if (!(aim() instanceof BlockHitResult block) || block.getType() != HitResult.Type.BLOCK || isSpectator()) return;
        BlockState state = level().getBlockState(block.getBlockPos());
        if (!block.getBlockPos().equals(digs)) {
            drop();
            digs = block.getBlockPos();
            dug = 0;
            act(ServerboundPlayerActionPacket.Action.START_DESTROY_BLOCK, block.getDirection());
            return;
        }
        dug += state.getDestroyProgress(this, level(), digs);
        wave(InteractionHand.MAIN_HAND);
        if (dug >= 1) {
            act(ServerboundPlayerActionPacket.Action.STOP_DESTROY_BLOCK, block.getDirection());
            digs = null;
        }
    }

    private void drop() {
        if (digs != null) act(ServerboundPlayerActionPacket.Action.ABORT_DESTROY_BLOCK, net.minecraft.core.Direction.UP);
        digs = null;
    }

    private void act(ServerboundPlayerActionPacket.Action what, net.minecraft.core.Direction side) {
        gameMode.handleBlockBreakAction(digs, what, side, level().getMaxY(), 0);
    }

    /** Click on a slot of what is open, or on one of its buttons. */
    public void slot(int n, boolean shift) {
        containerMenu.clicked(n, 0, shift ? ContainerInput.QUICK_MOVE : ContainerInput.PICKUP, this);
        containerMenu.broadcastChanges();
    }

    public void choose(int n) {
        if (page != null && n < page.choices.size()) {
            int token = page.token;
            page = null;
            mcforall.runtime.behavior.Talk.chosen(this, token, n);
        } else if (containerMenu instanceof MerchantMenu shop) {
            shop.setSelectionHint(n);
            shop.tryMoveItems(n);
        } else if (containerMenu.clickMenuButton(this, n)) containerMenu.broadcastChanges();
    }

    public void shut() {
        page = null;
        if (containerMenu != inventoryMenu) doCloseContainer();
        title = "";
    }

    // ---- what it hears ----

    /** A page of a conversation opens, where that is no chest. */
    public void page(List<Component> choices, int token) {
        page = new Page(choices.stream().map(Component::getString).toList(), token);
    }

    public void titled(String title) {
        this.title = title;
    }

    private void hear(Packet<?> packet) {
        if (packet instanceof BundlePacket<?> all) all.subPackets().forEach(this::hear);
        else if (packet instanceof ClientboundChunkBatchFinishedPacket) answers.add(() -> connection.handleChunkBatchReceived(new ServerboundChunkBatchReceivedPacket(64)));
        else if (packet instanceof ClientboundPlayerPositionPacket to) {
            //? if >=1.21.3
            int id = to.id();
            //? else
            //~ int id = to.getId();
            //? end
            //? if >=26.3
            //~ answers.add(() -> connection.handleAcceptTeleportPacket(new ServerboundAcceptTeleportationPacket(id, getX(), getY(), getZ(), getYRot(), getXRot())));
            //? else
            answers.add(() -> connection.handleAcceptTeleportPacket(new ServerboundAcceptTeleportationPacket(id)));
            //? end
        //? if >=1.21.4
        } else if (packet instanceof net.minecraft.network.protocol.game.ClientboundRespawnPacket) {
            answers.add(this::ready);
        //? end
        } else if (packet instanceof ClientboundOpenScreenPacket open) {
            page = null;
            title = open.getTitle().getString();
        } else if (packet instanceof ClientboundContainerClosePacket) title = "";
        else if (packet instanceof ClientboundSystemChatPacket text && !text.overlay()) {
            chat.addLast(text.content().getString());
            said++;
            if (chat.size() > 20) chat.removeFirst();
        } else if (packet instanceof ClientboundBossEventPacket bar) bar.dispatch(new Bars());
        else if (packet instanceof ClientboundSetObjectivePacket list) {
            Objective there = lists.getObjective(list.getObjectiveName());
            if (there != null && list.getMethod() != ClientboundSetObjectivePacket.METHOD_CHANGE) lists.removeObjective(there);
            if (list.getMethod() == ClientboundSetObjectivePacket.METHOD_ADD) lists.addObjective(list.getObjectiveName(), ObjectiveCriteria.DUMMY, list.getDisplayName(), list.getRenderType(), false, null);
            else if (there != null && list.getMethod() == ClientboundSetObjectivePacket.METHOD_CHANGE) there.setDisplayName(list.getDisplayName());
        } else if (packet instanceof ClientboundSetDisplayObjectivePacket at) lists.setDisplayObjective(at.getSlot(), lists.getObjective(at.getObjectiveName() == null ? "" : at.getObjectiveName()));
        else if (packet instanceof ClientboundSetScorePacket line && lists.getObjective(line.objectiveName()) != null) {
            ScoreAccess score = lists.getOrCreatePlayerScore(ScoreHolder.forNameOnly(line.owner()), lists.getObjective(line.objectiveName()));
            score.set(line.score());
            score.display(line.display().orElse(null));
        } else if (packet instanceof ClientboundResetScorePacket line) {
            ScoreHolder who = ScoreHolder.forNameOnly(line.owner());
            Objective list = line.objectiveName() == null ? null : lists.getObjective(line.objectiveName());
            if (line.objectiveName() == null) lists.resetAllPlayerScores(who);
            else if (list != null) lists.resetSinglePlayerScore(who, list);
        }
        else if (packet instanceof ClientboundCustomPayloadPacket ours) hear(ours.payload());
    }

    private void hear(CustomPacketPayload p) {
        if (p instanceof EffectFromPayload from) hear(from.effect());
        else if (p instanceof EffectPayload e) {
            EffectDefinition d = Effects.get(e.effect());
            started++;
            effects.add(new long[]{level().getGameTime() + (long) Math.ceil(20 * Math.max(e.length(), d == null ? 0 : d.length()))});
            played.addLast(e.effect().toString());
            if (played.size() > 20) played.removeFirst();
        } else if (p instanceof FogPayload f) fog = f.fog().isPresent();
        else if (p instanceof StatusPayload s) {
            statuses = new JsonArray();
            s.all().forEach(x -> statuses.add(x.id() + " " + x.level()));
        }
    }

    private final class Bars implements ClientboundBossEventPacket.Handler {
        @Override
        public void add(UUID id, Component name, float much, BossEvent.BossBarColor color, BossEvent.BossBarOverlay overlay, boolean dark, boolean music, boolean fog) {
            JsonArray bar = new JsonArray();
            bar.add(name.getString());
            bar.add(much);
            bars.put(id, bar);
        }

        @Override
        public void remove(UUID id) {
            bars.remove(id);
        }

        @Override
        public void updateProgress(UUID id, float much) {
            if (bars.containsKey(id)) bars.get(id).set(1, new com.google.gson.JsonPrimitive(much));
        }

        @Override
        public void updateName(UUID id, Component name) {
            if (bars.containsKey(id)) bars.get(id).set(0, new com.google.gson.JsonPrimitive(name.getString()));
        }
    }

    /** Writes what it knows now, like the client of the lab. What only a screen can tell is not in it. */
    public void view(Path file) throws IOException {
        JsonObject root = new JsonObject(), words = new JsonObject();
        HitResult at = aim();
        root.addProperty("guest", true);
        root.addProperty("tick", level().getGameTime());
        root.add("player", Report.describe(this));
        root.addProperty("fog", fog ? 1 : 0);
        root.addProperty("light", level().getBrightness(LightLayer.BLOCK, BlockPos.containing(getEyePosition())));
        long now = level().getGameTime();
        effects.removeIf(e -> e[0] < now);
        root.addProperty("effects", effects.size());
        root.addProperty("effects_started", started);
        JsonArray names = new JsonArray(), lines = new JsonArray(), above = new JsonArray(), near = new JsonArray();
        played.forEach(names::add);
        root.add("played", names);
        root.addProperty("deaths", deaths);
        root.add("open", open());
        root.add("statuses", statuses);
        chat.forEach(lines::add);
        bars.values().forEach(above::add);
        words.add("side", Report.side(lists));
        words.add("bars", above);
        words.add("chat", lines);
        words.addProperty("said", said);
        root.add("words", words);
        root.addProperty("aims_at", at instanceof EntityHitResult on ? on.getEntity().getId() + "" : null);
        root.addProperty("block", at instanceof BlockHitResult b && b.getType() == HitResult.Type.BLOCK ? level().getBlockState(b.getBlockPos()).toString() : null);
        level().getEntities(this, getBoundingBox().inflate(SEES), e -> !(e instanceof BodyPart)).forEach(e -> near.add(Report.describe(e)));
        root.add("entities", near);
        Path tmp = file.resolveSibling(file.getFileName() + ".tmp");
        Files.writeString(tmp, root.toString());
        Files.move(tmp, file, java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
    }

    /** What is open, like the client tells it. In place of pixels each button and slot has its number, and -1 or -2 after it for which of the two it is. */
    private com.google.gson.JsonElement open() {
        boolean chest = containerMenu != inventoryMenu && !(containerMenu instanceof InventoryMenu);
        if (!chest && page == null) return JsonNull.INSTANCE;
        JsonObject o = new JsonObject();
        JsonArray buttons = new JsonArray(), slots = new JsonArray();
        o.addProperty("kind", page != null ? "Screen" : containerMenu instanceof MerchantMenu ? "Merchant" : "Container");
        o.addProperty("title", title);
        if (page != null) for (String c : page.choices) buttons.add(place(c, buttons.size(), -1));
        else {
            if (containerMenu instanceof MerchantMenu shop) for (int i = 0; i < shop.getOffers().size(); i++) buttons.add(place("", i, -1));
            for (Slot s : containerMenu.slots) slots.add(place(s.hasItem() ? s.getItem().getHoverName().getString() : "", slots.size(), -2));
        }
        o.add("buttons", buttons);
        o.add("slots", slots);
        return o;
    }

    private static JsonArray place(String text, int n, int kind) {
        JsonArray out = new JsonArray();
        out.add(text);
        out.add(n);
        out.add(kind);
        return out;
    }

    //? if >=1.21.11
    /** Its side of the connection, which it takes as its own by being made. It gets up where it is, and the game would wait forever for somebody who died to come back as another one. */
    private static final class Ears extends net.minecraft.server.network.ServerGamePacketListenerImpl {
        Ears(MinecraftServer server, net.minecraft.network.Connection wire, ServerPlayer who, CommonListenerCookie cookie) {
            super(server, wire, who, cookie);
        }

        @Override
        public boolean hasClientLoaded() {
            return true;
        }
    }
    //? end

    /** A connection to nowhere: what would go over it, the guest hears. */
    private static final class Wire extends net.minecraft.network.Connection {
        private Guest guest;

        Wire() {
            super(PacketFlow.SERVERBOUND);
            new EmbeddedChannel(this);
        }

        @Override
        //? if >=1.21.6
        public void send(Packet<?> packet, ChannelFutureListener done, boolean flush) {
        //? else
        //~ public void send(Packet<?> packet, net.minecraft.network.PacketSendListener done, boolean flush) {
        //? end
            if (guest != null) guest.hear(packet);
        }

        @Override
        public <T extends PacketListener> void setupInboundProtocol(ProtocolInfo<T> protocol, T listener) {}

        @Override
        public void setupOutboundProtocol(ProtocolInfo<?> protocol) {}

        @Override
        public void setReadOnly() {}

        @Override
        public void handleDisconnection() {}
    }

    private static final Deque<Runnable> WORK = new ArrayDeque<>();

    /** Does what was asked. Not in the command that asks it: what a command makes another one do waits until the first is over, so a mod would not hear how its own commands went. */
    static void work() {
        for (Runnable next; (next = WORK.poll()) != null; ) {
            try {
                next.run();
            } catch (RuntimeException e) {
                mcforall.runtime.McForAll.LOGGER.error("[MCForAll] the guest", e);
            }
        }
    }

    static final Set<String> ACTIONS = Set.of("join", "leave", "view", "down", "up", "click", "sneak", "slot", "choose", "shut");

    /** {@code /mcfa guest <what>}: returns what went wrong, or null. */
    public static String act(MinecraftServer server, String words, Path file) throws IOException {
        String[] w = words.split(" ");
        Clock.asked();
        if (!ACTIONS.contains(w[0])) return "a guest cannot " + w[0];
        if (w[0].equals("join")) {
            join(server, w[1]);
            return null;
        }
        if (w[0].equals("leave")) {
            leave();
            return null;
        }
        Guest g = here;
        if (g == null) return "there is no guest";
        if (w[0].equals("view")) {
            work();
            g.view(file);
            return null;
        }
        int n = w.length > 1 && w[1].matches("\\d+") ? Integer.parseInt(w[1]) : 0;
        boolean on = w[w.length - 1].equals("true");
        WORK.add(switch (w[0]) {
            case "down" -> () -> g.button(n, true);
            case "up" -> () -> g.button(n, false);
            case "click" -> () -> {
                g.button(n, true);
                g.button(n, false);
            };
            case "sneak" -> () -> g.sneak(on);
            case "slot" -> () -> g.slot(n, on);
            case "choose" -> () -> g.choose(n);
            default -> g::shut;
        });
        return null;
    }
}
