package mcforall.runtime.geyser;

import mcforall.runtime.McForAll;
import mcforall.runtime.OwnBlock;
import mcforall.runtime.OwnBlocks;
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

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Tells Geyser about our blocks. Every look of a block, for every side that its front looks at, is a block of its own on Bedrock: "mod:name_1_east".
 */
final class BlockBridge {
    private static final String[] SIDES = {"north", "east", "south", "west"};

    private BlockBridge() {}

    static void define(GeyserDefineCustomBlocksEvent event) {
        if (OwnBlocks.all().isEmpty()) return;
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
                    event.registerOverride(state(block, s, boxes), data.defaultBlockState());
                    states++;
                } catch (RuntimeException | LinkageError e) {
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

    private static JavaBlockState state(OwnBlock block, BlockState s, double[][] boxes) {
        OwnBlocks.Kind k = block.kind;
        JavaBoundingBox[] stops = !k.solid() ? new JavaBoundingBox[0] : Arrays.stream(boxes).map(b -> new JavaBoundingBox((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2, b[3] - b[0], b[4] - b[1], b[5] - b[2])).toArray(JavaBoundingBox[]::new);
        List<String> values = new ArrayList<>();
        for (var p : s.getProperties()) values.add(p.getName() + "=" + value(s, p));
        values.sort(null);
        return JavaBlockState.builder().identifier(k.id() + (values.isEmpty() ? "" : "[" + String.join(",", values) + "]"))
                .javaId(Block.getId(s)).stateGroupId(BuiltInRegistries.BLOCK.getId(block))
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
}
