package mcforall.runtime;

import com.mojang.brigadier.context.CommandContext;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.arguments.IdentifierArgument;
import net.minecraft.core.BlockPos;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.NbtAccounter;
import net.minecraft.nbt.NbtIo;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.levelgen.structure.templatesystem.JigsawReplacementProcessor;
import net.minecraft.world.level.levelgen.structure.templatesystem.StructurePlaceSettings;
import net.minecraft.world.level.levelgen.structure.templatesystem.StructureTemplate;
import net.minecraft.world.phys.Vec3;

import java.io.IOException;
import java.io.InputStream;
import java.util.stream.Stream;

/** Puts a plan of a structure down with its own (0, 0, 0) at a place. The game itself counts from the lowest corner of what is in it. */
final class Plans {
    private static final String CORNER = "mcforall_corner";      // in the file: that lowest corner, as it was drawn

    private Plans() {}

    /** The structures of mods: of the game itself there are hundreds. */
    static Stream<String> known(CommandSourceStack source) {
        return source.getLevel().getStructureManager().listTemplates().filter(id -> !id.getNamespace().equals("minecraft")).map(Identifier::toString);
    }

    /** {@code turn}: degrees to the right, in quarters. */
    static int put(CommandContext<CommandSourceStack> c, Vec3 at, float turn) {
        Identifier id = IdentifierArgument.getId(c, "structure");
        ServerLevel level = c.getSource().getLevel();
        StructureTemplate plan = level.getStructureManager().get(id).orElse(null);
        if (plan == null) {
            c.getSource().sendFailure(Component.literal("There is no structure " + id + ". One with more than one plan has a number: " + id + "_1"));
            return 0;
        }
        Rotation way = Rotation.values()[Math.floorMod(Math.round(turn / 90), 4)];
        BlockPos place = BlockPos.containing(at).offset(corner(level, id).rotate(way));
        StructurePlaceSettings how = new StructurePlaceSettings().setRotation(way).setRandom(level.getRandom()).addProcessor(JigsawReplacementProcessor.INSTANCE);
        if (!plan.placeInWorld(level, place, place, how, level.getRandom(), Block.UPDATE_CLIENTS)) {
            c.getSource().sendFailure(Component.literal(id + " could not be put there"));
            return 0;
        }
        int high = plan.getSize().getY(), below = Math.min(high, level.getMinY() - place.getY()), above = Math.min(high, place.getY() + high - level.getMinY() - level.getHeight());
        String lost = lost(below, "lowest", "below") + lost(above, "highest", "above");
        c.getSource().sendSuccess(() -> Component.literal(id + " stands at " + BlockPos.containing(at).toShortString() + lost), true);
        return 1;
    }

    private static String lost(int layers, String which, String side) {
        return layers <= 0 ? "" : ". Not there, because it is " + side + " the world: its " + which + (layers == 1 ? " layer" : " " + layers + " layers");
    }

    private static BlockPos corner(ServerLevel level, Identifier id) {
        Identifier file = Identifier.fromNamespaceAndPath(id.getNamespace(), "structure/" + id.getPath() + ".nbt");
        try (InputStream in = level.getServer().getResourceManager().open(file)) {
            if (!(NbtIo.readCompressed(in, NbtAccounter.unlimitedHeap()).get(CORNER) instanceof ListTag l) || l.size() != 3) return BlockPos.ZERO;
            return new BlockPos(Integer.parseInt(l.get(0).toString()), Integer.parseInt(l.get(1).toString()), Integer.parseInt(l.get(2).toString()));
        } catch (IOException e) {
            return BlockPos.ZERO;                        // somebody made it in the game
        }
    }
}
