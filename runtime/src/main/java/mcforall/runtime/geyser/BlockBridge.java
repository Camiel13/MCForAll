package mcforall.runtime.geyser;

import mcforall.runtime.McForAll;
import mcforall.runtime.OwnBlock;
import mcforall.runtime.OwnBlocks;
import net.minecraft.SharedConstants;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import org.geysermc.geyser.api.block.custom.CustomBlockData;
import org.geysermc.geyser.api.block.custom.NonVanillaCustomBlockData;
import org.geysermc.geyser.api.block.custom.component.BoxComponent;
import org.geysermc.geyser.api.block.custom.component.CustomBlockComponents;
import org.geysermc.geyser.api.block.custom.component.GeometryComponent;
import org.geysermc.geyser.api.block.custom.component.MaterialInstance;
import org.geysermc.geyser.api.block.custom.component.TransformationComponent;
import org.geysermc.geyser.api.block.custom.nonvanilla.JavaBlockState;
import org.geysermc.geyser.api.block.custom.nonvanilla.JavaBoundingBox;
import org.geysermc.geyser.api.event.lifecycle.GeyserDefineCustomBlocksEvent;

import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Tells Geyser about our blocks. Every look of a block, for every side that its front looks at, is a block of its own on Bedrock: "mod:name_1_east". Geyser speaks the language of one version of the
 * game. On another one ViaVersion translates in between, and makes air of every block that it does not know: {@link #translate} teaches it to let ours through.
 */
final class BlockBridge {
    private static final String[] SIDES = {"north", "east", "south", "west"};

    private BlockBridge() {}

    static void define(GeyserDefineCustomBlocksEvent event) {
        if (OwnBlocks.all().isEmpty()) return;
        List<Object> way;
        try {
            way = translate();
        } catch (ReflectiveOperationException | RuntimeException e) {
            McForAll.LOGGER.error("[MCForAll] This ViaVersion does not let blocks of mods through, so Bedrock players do not see them", e);
            return;
        }
        int states = 0;
        for (OwnBlock block : OwnBlocks.all().values()) {
            Map<String, CustomBlockData> made = new HashMap<>();
            for (BlockState s : block.getStateDefinition().getPossibleStates()) {
                int stage = block.stage(s);
                List<OwnBlocks.Look> looks = block.kind.looks(s);
                if (looks.isEmpty()) looks = block.kind.looks().subList(0, 1);              // a part that this look does not have is never in the world
                OwnBlocks.Form form = block.kind.forms().get(looks.get(0).form());
                int turn = block.kind.joins() == null ? looks.get(0).turn() : 0;
                String shape = block.kind.joins() == null ? form.file() : block.kind.id().getPath() + "." + block.beside(s), file = shape + (block.kind.turns() ? "_" + SIDES[turn] : "");
                double[][] boxes = looks.stream().flatMap(l -> Arrays.stream(block.kind.forms().get(l.form()).boxes()).map(b -> OwnBlocks.Kind.turned(b, l.turn()))).toArray(double[][]::new);
                try {
                    CustomBlockData data = made.get(file);
                    if (data == null) {
                        event.register(data = block(block.kind, stage, shape, form.texture(), turn == 0 ? boxes : form.boxes(), turn, file));
                        made.put(file, data);
                    }
                    event.registerOverride(state(block, s, boxes, way), data.defaultBlockState());
                    states++;
                } catch (RuntimeException | ReflectiveOperationException | LinkageError e) {
                    McForAll.LOGGER.error("[MCForAll] Geyser did not accept the block {}, so Bedrock players do not see it", s, e);
                }
            }
        }
        McForAll.LOGGER.info("[MCForAll] Geyser: {} states of {} blocks registered", states, OwnBlocks.all().size());
    }

    private static CustomBlockData block(OwnBlocks.Kind k, int stage, String shape, String texture, double[][] boxes, int turn, String file) {
        String mod = k.id().getNamespace();
        double[] all = around(boxes);
        CustomBlockComponents.Builder c = CustomBlockComponents.builder()
                .geometry(GeometryComponent.builder().identifier("geometry." + mod + ".block." + shape).build())
                .materialInstance("*", MaterialInstance.builder().texture(mod + ".block." + texture).renderMethod(switch (k.layer()) { case "cutout" -> "alpha_test"; case "translucent" -> "blend"; default -> "opaque"; }).faceDimming(k.solid()).ambientOcclusionExponent(k.solid() ? 1 : 0).build())
                .selectionBox(box(all)).lightEmission(k.light()[stage]).lightDampening(k.full() ? 15 : 0).friction(Math.min(0.9f, 1 - k.friction()));
        if (k.solid()) c.collisionBoxes(Arrays.stream(boxes).map(BlockBridge::box).toList());
        else c.collisionBoxes(List.of(BoxComponent.emptyBox()));
        if (k.hardness() >= 0) c.destructibleByMining(k.hardness());
        if (turn != 0) c.transformation(new TransformationComponent(0, 360 - 90 * turn, 0));
        return NonVanillaCustomBlockData.builder().namespace(mod).name(file).components(c.build()).build();
    }

    private static JavaBlockState state(OwnBlock block, BlockState s, double[][] boxes, List<Object> way) throws ReflectiveOperationException {
        OwnBlocks.Kind k = block.kind;
        JavaBoundingBox[] stops = !k.solid() ? new JavaBoundingBox[0] : Arrays.stream(boxes).map(b -> new JavaBoundingBox((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2, b[3] - b[0], b[4] - b[1], b[5] - b[2])).toArray(JavaBoundingBox[]::new);
        List<String> values = new ArrayList<>();
        for (var p : s.getProperties()) values.add(p.getName() + "=" + value(s, p));
        values.sort(null);
        return JavaBlockState.builder().identifier(k.id() + (values.isEmpty() ? "" : "[" + String.join(",", values) + "]"))
                .javaId(through(way, "getNewBlockStateId", Block.getId(s))).stateGroupId(through(way, "getNewBlockId", BuiltInRegistries.BLOCK.getId(block)))
                .blockHardness(k.hardness()).waterlogged(false).collision(stops).canBreakWithHand(!k.needsTool()).pistonBehavior(!k.solid() ? "destroy" : k.large() ? "block" : "normal").build();
    }

    private static <T extends Comparable<T>> String value(BlockState s, net.minecraft.world.level.block.state.properties.Property<T> p) {
        return p.getName(s.getValue(p));
    }

    /** Bedrock measures in pixels, with x and z from the middle. Before the block turns, and its x goes the other way than that of Java. */
    private static BoxComponent box(double[] b) {
        return new BoxComponent((float) (8 - b[3] * 16), (float) (b[1] * 16), (float) (b[2] * 16 - 8), (float) ((b[3] - b[0]) * 16), (float) ((b[4] - b[1]) * 16), (float) ((b[5] - b[2]) * 16));
    }

    private static double[] around(double[][] boxes) {
        double[] out = {1, 1, 1, 0, 0, 0};
        for (double[] b : boxes) for (int i = 0; i < 3; i++) {
            out[i] = Math.min(out[i], b[i]);
            out[i + 3] = Math.max(out[i + 3], b[i + 3]);
        }
        return out;
    }

    // ---- ViaVersion ----

    private static int through(List<Object> way, String what, int id) throws ReflectiveOperationException {
        for (Object data : way) {
            id = (int) Class.forName("com.viaversion.viaversion.api.data.MappingData").getMethod(what, int.class).invoke(data, id);
        }
        return id;
    }

    /** The lists of numbers between the version of this server and that of Geyser, which from now on also know blocks of mods: those come after the blocks of the game, on both sides. */
    private static List<Object> translate() throws ReflectiveOperationException {
        int from = SharedConstants.getProtocolVersion(), to = (int) Class.forName("org.geysermc.geyser.network.bedrock.GameProtocol").getMethod("getJavaProtocolVersion").invoke(null);
        if (from == to) return List.of();
        String api = "com.viaversion.viaversion.api.";
        Object manager = Class.forName(api + "Via").getMethod("getManager").invoke(null), protocols = Class.forName(api + "ViaManager").getMethod("getProtocolManager").invoke(manager);
        Class<?> all = Class.forName(api + "protocol.ProtocolManager"), one = Class.forName(api + "protocol.Protocol"), database = Class.forName(api + "data.MappingDataBase");
        List<?> path = (List<?>) all.getMethod("getProtocolPath", int.class, int.class).invoke(protocols, to, from);
        if (path == null) throw new IllegalStateException("no way from " + from + " to " + to);
        List<Object> out = new ArrayList<>();
        int states = Block.BLOCK_STATE_REGISTRY.size(), blocks = BuiltInRegistries.BLOCK.size();
        for (Object step : path.reversed()) {                        // the path goes from the player to the server, and blocks go the other way
            Object protocol = Class.forName(api + "protocol.ProtocolPathEntry").getMethod("protocol").invoke(step);
            all.getMethod("completeMappingDataLoading", Class.class).invoke(protocols, protocol.getClass());
            Object data = one.getMethod("getMappingData").invoke(protocol);
            if (!database.isInstance(data)) continue;                // nothing changed between these two
            states = longer(database.getDeclaredField("blockStateMappings"), data, states);
            blocks = longer(database.getDeclaredField("blockMappings"), data, blocks);
            out.add(data);
        }
        return out;
    }

    /** Let one list go on after its end, up to {@code size}. Returns how long the numbers on the other side are then. */
    private static int longer(Field field, Object data, int size) throws ReflectiveOperationException {
        field.setAccessible(true);
        Object old = field.get(data);
        if (old == null) return size;
        Class<?> mappings = Class.forName("com.viaversion.viaversion.api.data.Mappings");
        int ends = (int) mappings.getMethod("size").invoke(old), starts = (int) mappings.getMethod("mappedSize").invoke(old), more = size - ends;
        field.set(data, Proxy.newProxyInstance(mappings.getClassLoader(), interfaces(old.getClass()), (self, method, given) -> {
            switch (method.getName()) {
                case "getNewId", "getNewIdOrDefault", "contains" -> {
                    int id = (int) given[0];
                    if (id >= ends && id < size) return method.getName().equals("contains") ? (Object) true : (Object) (starts + id - ends);
                }
                case "size" -> { return size; }
                case "mappedSize" -> { return starts + more; }
                case "isIdentity", "isIntIdIdentity" -> { if (starts != ends) return false; }
                default -> { }
            }
            try {
                return method.invoke(old, given);
            } catch (InvocationTargetException e) {
                throw e.getCause();
            }
        }));
        return starts + more;
    }

    private static Class<?>[] interfaces(Class<?> of) {
        List<Class<?>> out = new ArrayList<>();
        for (Class<?> c = of; c != null; c = c.getSuperclass()) for (Class<?> i : c.getInterfaces()) if (!out.contains(i)) out.add(i);
        return out.toArray(Class<?>[]::new);
    }
}
