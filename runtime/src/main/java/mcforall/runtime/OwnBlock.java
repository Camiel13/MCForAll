package mcforall.runtime;

import mcforall.runtime.behavior.Names;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.TagKey;
import net.minecraft.util.RandomSource;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.context.BlockPlaceContext;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelReader;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.BonemealableBlock;
import net.minecraft.world.level.block.EntityBlock;
import net.minecraft.world.level.block.Mirror;
import net.minecraft.world.level.block.Rotation;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityTicker;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.StateDefinition;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.BooleanProperty;
import net.minecraft.world.level.block.state.properties.Half;
import net.minecraft.world.level.block.state.properties.StairsShape;
import net.minecraft.world.level.block.state.properties.EnumProperty;
import net.minecraft.world.level.block.state.properties.IntegerProperty;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.Shapes;
import net.minecraft.world.phys.shapes.VoxelShape;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** One block of our mods. Everything about it comes from its {@link OwnBlocks.Kind}. */
public class OwnBlock extends Block implements BonemealableBlock {
    static final EnumProperty<Direction> FACING = BlockStateProperties.HORIZONTAL_FACING;
    static final BooleanProperty POWERED = BlockStateProperties.POWERED;
    private static final EnumProperty<Half> HALF = BlockStateProperties.HALF;
    private static final EnumProperty<StairsShape> SHAPE = BlockStateProperties.STAIRS_SHAPE;
    private static final Map<Direction, BooleanProperty> BESIDE = net.minecraft.world.level.block.PipeBlock.PROPERTY_BY_DIRECTION;
    private static final Map<Integer, IntegerProperty> STAGES = new HashMap<>(), PARTS = new HashMap<>();
    private static final int STEP = 10;                    // ticks before somebody who stands on it counts again
    private static OwnBlocks.Kind making;                  // the game asks for the states before our own fields are there

    public OwnBlocks.Kind kind;                            // changes only in the lab, see Live
    private final Map<BlockState, VoxelShape> shapes = new HashMap<>(), stops = new HashMap<>();
    private final Map<String, Long> ready = new HashMap<>();
    private List<OwnBlocks.Does> does;
    private List<OwnBlocks.Fuel> fuel;

    OwnBlock(OwnBlocks.Kind kind, Properties p) {
        super(p);
        this.kind = kind;
        BlockState s = defaultBlockState();
        if (kind.turns()) s = s.setValue(FACING, Direction.NORTH);
        if (kind.stages() > 1) s = s.setValue(stages(kind), 0);
        if (watchesPower(kind)) s = s.setValue(POWERED, false);
        if (kind.large()) s = s.setValue(parts(kind), 0);
        if (kind.flips()) s = s.setValue(HALF, Half.BOTTOM);
        if (kind.corners()) s = s.setValue(SHAPE, StairsShape.STRAIGHT);
        if (kind.joins() != null) for (Direction d : ways(kind)) s = s.setValue(BESIDE.get(d), false);
        registerDefaultState(s);
        for (BlockState one : getStateDefinition().getPossibleStates()) {
            shapes.put(one, shape(one, false));
            stops.put(one, shape(one, true));
        }
    }

    private static List<Direction> ways(OwnBlocks.Kind k) {
        return k.joins().ends() ? List.of(Direction.values()) : List.of(Direction.NORTH, Direction.EAST, Direction.SOUTH, Direction.WEST);
    }

    private static IntegerProperty parts(OwnBlocks.Kind k) {
        return PARTS.computeIfAbsent(k.cells().size(), n -> IntegerProperty.create("part", 0, n - 1));
    }

    static OwnBlock of(OwnBlocks.Kind kind, Properties p) {
        making = kind;
        return kind.holds() > 0 ? new Holding(kind, p) : new OwnBlock(kind, p);
    }

    private static IntegerProperty stages(OwnBlocks.Kind k) {
        return STAGES.computeIfAbsent(k.stages(), n -> IntegerProperty.create("stage", 0, n - 1));
    }

    static int stage(BlockState s, OwnBlocks.Kind k) {
        return k.stages() > 1 ? s.getValue(stages(k)) : 0;
    }

    public int stage(BlockState s) {
        return stage(s, kind);
    }

    // ---- one that is larger than a block: every part of it is a block of its own, and all of them come and go together ----

    BlockState part(BlockState s, int part) {
        return kind.large() ? s.setValue(parts(kind), part) : s;
    }

    /** Whether the look that it has now has something in this part. */
    boolean present(BlockState s) {
        return !kind.large() || !kind.looks(s).isEmpty();
    }

    private int part(BlockState s) {
        return kind.large() ? s.getValue(parts(kind)) : 0;
    }

    /** Where a part is, when the first one is at {@code first}. */
    BlockPos cell(BlockState s, BlockPos first, int part) {
        int[] c = kind.cells().get(part);
        if (part == 0 || !kind.turns()) return first.offset(c[0], c[1], c[2]);
        return switch (s.getValue(FACING)) {
            case EAST -> first.offset(-c[2], c[1], c[0]);
            case SOUTH -> first.offset(-c[0], c[1], -c[2]);
            case WEST -> first.offset(c[2], c[1], -c[0]);
            default -> first.offset(c[0], c[1], c[2]);
        };
    }

    /** Where the first part is of the one that this is a part of. */
    BlockPos first(BlockState s, BlockPos pos) {
        return kind.large() ? pos.subtract(cell(s, BlockPos.ZERO, part(s))) : pos;
    }

    /** Whether the part that has to be here is here. */
    private boolean same(BlockState s, int part, BlockState there) {
        return there.is(this) && part(there) == part && stage(there) == stage(s) && (!kind.turns() || there.getValue(FACING) == s.getValue(FACING));
    }

    /** Puts all of it there, in place of what was there of {@code before}. Nothing happens and it says so when something is in the way. */
    boolean put(Level level, BlockPos first, BlockState s) {
        return change(level, first, null, s);
    }

    private static boolean change(Level level, BlockPos first, BlockState before, BlockState after) {
        Map<BlockPos, BlockState> old = cells(first, before), now = cells(first, after);
        for (BlockPos at : now.keySet()) if (!at.equals(first) && !old.containsKey(at) && (!level.isInWorldBounds(at) || !level.getBlockState(at).canBeReplaced())) return false;
        int quiet = UPDATE_CLIENTS | UPDATE_KNOWN_SHAPE | UPDATE_SUPPRESS_DROPS;                // or the parts that stand there already would miss the others, and go
        for (BlockPos at : old.keySet()) if (!now.containsKey(at)) level.setBlock(at, Blocks.AIR.defaultBlockState(), quiet);
        now.forEach((at, s) -> {
            if (!at.equals(first)) level.setBlock(at, s, quiet);
        });
        level.setBlock(first, now.get(first), quiet);
        now.putAll(old);
        for (BlockPos at : now.keySet()) {
            BlockState there = level.getBlockState(at);
            level.updateNeighborsAt(at, there.getBlock());
            there.updateNeighbourShapes(level, at, UPDATE_ALL);
        }
        return true;
    }

    private static Map<BlockPos, BlockState> cells(BlockPos first, BlockState s) {
        Map<BlockPos, BlockState> out = new java.util.LinkedHashMap<>();
        if (s == null) return out;
        if (!(s.getBlock() instanceof OwnBlock b) || !b.kind.large()) {
            out.put(first, s);
            return out;
        }
        for (int i = 0; i < b.kind.cells().size(); i++) if (b.present(b.part(s, i))) out.put(b.cell(s, first, i), b.part(s, i));
        return out;
    }

    /** Another of its own looks, for all of it. */
    void look(Level level, BlockPos first, BlockState s, int stage) {
        BlockState next = part(s, 0).setValue(stages(kind), stage);
        if (kind.large()) change(level, first, part(s, 0), next);
        else level.setBlock(first, next, 3);
    }

    // ---- one that goes with what is beside it ----

    private boolean joins(LevelReader level, BlockPos pos, Direction side) {
        BlockPos at = pos.relative(side);
        BlockState there = level.getBlockState(at);
        if (there.is(this)) return true;
        for (String n : kind.joins().to()) if (named(there, n)) return true;
        return kind.joins().solid() && !isExceptionForConnection(there) && there.isFaceSturdy(level, at, side.getOpposite());
    }

    private static boolean named(BlockState s, String n) {
        return n.startsWith("#") ? s.is(TagKey.create(Registries.BLOCK, Identifier.parse(n.substring(1)))) : BuiltInRegistries.BLOCK.getKey(s.getBlock()).toString().equals(n);
    }

    /** The first letters of the sides where it joins something, for the name of its shape on Bedrock. "0" without any. */
    public String beside(BlockState s) {
        StringBuilder out = new StringBuilder();
        for (Direction d : List.of(Direction.NORTH, Direction.EAST, Direction.SOUTH, Direction.WEST, Direction.UP, Direction.DOWN)) if (ways(kind).contains(d) && s.getValue(BESIDE.get(d))) out.append(d.getSerializedName().charAt(0));
        return out.isEmpty() ? "0" : out.toString();
    }

    /** What it is with these neighbors. */
    private BlockState beside(BlockState s, LevelReader level, BlockPos pos) {
        if (kind.joins() != null) for (Direction d : ways(kind)) s = s.setValue(BESIDE.get(d), joins(level, pos, d));
        return kind.corners() ? s.setValue(SHAPE, corner(s, level, pos)) : s;
    }

    /** As the stairs of the game do it. Theirs are named after the way that they go up; ours look at who put them there. */
    private StairsShape corner(BlockState s, LevelReader level, BlockPos pos) {
        Direction up = s.getValue(FACING).getOpposite();
        Direction behind = goesUp(s, level, pos, up), before = goesUp(s, level, pos, up.getOpposite());
        if (behind != null && behind.getAxis() != up.getAxis() && goesUp(s, level, pos, behind.getOpposite()) != up) return behind == up.getCounterClockWise() ? StairsShape.OUTER_LEFT : StairsShape.OUTER_RIGHT;
        if (before != null && before.getAxis() != up.getAxis() && goesUp(s, level, pos, before) != up) return before == up.getCounterClockWise() ? StairsShape.INNER_LEFT : StairsShape.INNER_RIGHT;
        return StairsShape.STRAIGHT;
    }

    /** Which way one like it goes up on that side, or null when there is none. */
    private Direction goesUp(BlockState s, LevelReader level, BlockPos pos, Direction side) {
        BlockState there = level.getBlockState(pos.relative(side));
        return there.is(this) && (!kind.flips() || there.getValue(HALF) == s.getValue(HALF)) ? there.getValue(FACING).getOpposite() : null;
    }

    private static boolean watchesPower(OwnBlocks.Kind k) {
        return k.does().stream().map(d -> Deed.text(d, "event")).anyMatch(e -> e.equals("powered") || e.equals("unpowered"));
    }

    /** The names of items are only known when all mods are loaded, so this is read when it is needed. */
    private List<OwnBlocks.Does> does() {
        if (does == null) does = kind.does().stream().map(OwnBlocks::does).toList();
        return does;
    }

    List<OwnBlocks.Fuel> fuel() {
        if (fuel == null) fuel = kind.fuel().stream().map(OwnBlocks::fuel).toList();
        return fuel;
    }

    /** From now on it does and makes what this says. */
    void now(OwnBlocks.Kind k) {
        kind = kind.with(k.makes(), k.does(), k.fuel());
        does = null;
        fuel = null;
    }

    /** {@code stops}: what stops you there, which is higher than it looks for a fence. */
    private VoxelShape shape(BlockState s, boolean stops) {
        VoxelShape all = Shapes.empty();
        for (OwnBlocks.Look look : kind.looks(s)) for (double[] box : kind.forms().get(look.form()).boxes()) {
            double[] b = OwnBlocks.Kind.turned(box, look.turn());
            all = Shapes.or(all, Shapes.box(b[0], b[1], b[2], b[3], stops && kind.high() ? 1.5 : b[4], b[5]));
        }
        return all.optimize();
    }

    @Override
    protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> states) {
        if (making.turns()) states.add(FACING);
        if (making.stages() > 1) states.add(stages(making));
        if (watchesPower(making)) states.add(POWERED);
        if (making.large()) states.add(parts(making));
        if (making.flips()) states.add(HALF);
        if (making.corners()) states.add(SHAPE);
        if (making.joins() != null) for (Direction d : ways(making)) states.add(BESIDE.get(d));
    }

    @Override
    protected VoxelShape getShape(BlockState s, BlockGetter level, BlockPos pos, CollisionContext who) {
        return shapes.get(s);
    }

    @Override
    protected VoxelShape getCollisionShape(BlockState s, BlockGetter level, BlockPos pos, CollisionContext who) {
        return kind.solid() ? stops.get(s) : Shapes.empty();
    }

    /** Between two blocks of the same glass there is nothing to see. */
    @Override
    protected boolean skipRendering(BlockState s, BlockState next, Direction side) {
        return kind.full() || !kind.layer().equals("translucent") || !next.is(this) ? super.skipRendering(s, next, side) : true;
    }

    @Override
    public BlockState getStateForPlacement(BlockPlaceContext c) {
        BlockState s = defaultBlockState();
        if (kind.turns()) s = s.setValue(FACING, c.getHorizontalDirection().getOpposite());
        if (kind.flips() && (c.getClickedFace() == Direction.DOWN || c.getClickedFace() != Direction.UP && c.getClickLocation().y - c.getClickedPos().getY() > 0.5)) s = s.setValue(HALF, Half.TOP);
        s = beside(s, c.getLevel(), c.getClickedPos());
        return watchesPower(kind) ? s.setValue(POWERED, powered(s, c.getLevel(), c.getClickedPos())) : s;
    }

    @Override
    protected BlockState rotate(BlockState s, Rotation turn) {
        BlockState out = kind.turns() ? s.setValue(FACING, turn.rotate(s.getValue(FACING))) : s;
        if (kind.joins() != null) for (Direction d : ways(kind)) out = out.setValue(BESIDE.get(turn.rotate(d)), s.getValue(BESIDE.get(d)));
        return out;
    }

    @Override
    protected BlockState mirror(BlockState s, Mirror mirror) {
        BlockState out = kind.turns() ? s.setValue(FACING, mirror.mirror(s.getValue(FACING))) : s;
        if (kind.joins() != null) for (Direction d : ways(kind)) out = out.setValue(BESIDE.get(mirror.mirror(d)), s.getValue(BESIDE.get(d)));
        return out;
    }

    @Override
    protected boolean canSurvive(BlockState s, LevelReader level, BlockPos pos) {
        if (kind.ground().isEmpty() || kind.cells().get(part(s))[1] != 0) return true;
        BlockState below = level.getBlockState(pos.below());
        return kind.ground().stream().anyMatch(n -> named(below, n));
    }

    /** What becomes of it when something beside it changes. It looks in the world itself: the game may tell of a block that is not there any more, when redstone opens a door. */
    private BlockState after(BlockState s, LevelReader level, BlockPos pos, Direction side) {
        if (!s.canSurvive(level, pos)) return Blocks.AIR.defaultBlockState();
        if (kind.large()) {
            BlockPos first = first(s, pos), at = pos.relative(side);
            for (int i = 0; i < kind.cells().size(); i++) if (cell(s, first, i).equals(at) && present(part(s, i)) && !same(s, i, level.getBlockState(at))) return Blocks.AIR.defaultBlockState();
        }
        return beside(s, level, pos);
    }

    //? if >=1.21.3
    @Override
    protected BlockState updateShape(BlockState s, LevelReader level, net.minecraft.world.level.ScheduledTickAccess ticks, BlockPos pos, Direction side, BlockPos other, BlockState next, RandomSource random) {
        return after(s, level, pos, side);
    }

    @Override
    protected void neighborChanged(BlockState s, Level level, BlockPos pos, Block from, net.minecraft.world.level.redstone.Orientation way, boolean moved) {
        power(s, level, pos);
    }
    //? else
    //~ @Override
    //~ protected BlockState updateShape(BlockState s, Direction side, BlockState next, net.minecraft.world.level.LevelAccessor level, BlockPos pos, BlockPos other) {
    //~     return after(s, level, pos, side);
    //~ }
    //~
    //~ @Override
    //~ protected void neighborChanged(BlockState s, Level level, BlockPos pos, Block from, BlockPos other, boolean moved) {
    //~     power(s, level, pos);
    //~ }
    //? end

    private void power(BlockState s, Level level, BlockPos pos) {
        if (!(level instanceof ServerLevel server) || !watchesPower(kind) || !level.getBlockState(pos).is(this)) return;
        BlockPos first = first(s, pos);
        BlockState here = level.getBlockState(first);
        if (!here.is(this) || powered(here, level, first) == here.getValue(POWERED)) return;
        boolean now = !here.getValue(POWERED);
        if (kind.large()) change(level, first, here, here.setValue(POWERED, now));
        else level.setBlock(first, here.setValue(POWERED, now), 3);
        happens(now ? "powered" : "unpowered", server, first, null, null);
    }

    private boolean powered(BlockState s, Level level, BlockPos first) {
        for (int i = 0; i < kind.cells().size(); i++) if (present(part(s, i)) && level.hasNeighborSignal(cell(s, first, i))) return true;
        return false;
    }

    @Override
    protected boolean isSignalSource(BlockState s) {
        return kind.power() > 0;
    }

    @Override
    protected int getSignal(BlockState s, BlockGetter level, BlockPos pos, Direction side) {
        return kind.power();
    }

    //? if >=1.21.4
    @Override
    protected ItemStack getCloneItemStack(LevelReader level, BlockPos pos, BlockState s, boolean data) {
        return OwnItems.stack(kind.id(), 1, level.registryAccess());
    }
    //? else
    //~ @Override
    //~ public ItemStack getCloneItemStack(LevelReader level, BlockPos pos, BlockState s) {
    //~     return OwnItems.stack(kind.id(), 1, level.registryAccess());
    //~ }
    //? end

    // ---- growing ----

    private boolean ripe(BlockState s) {
        return kind.grows() == null || stage(s) == kind.stages() - 1;
    }

    private void grow(BlockState s, ServerLevel level, BlockPos pos, int by) {
        int next = Math.min(kind.stages() - 1, stage(s) + by);
        BlockPos first = first(s, pos);
        if (kind.large() ? !change(level, first, part(s, 0), part(s, 0).setValue(stages(kind), next)) : !level.setBlock(first, s.setValue(stages(kind), next), 2)) return;       // no room above it
        if (next == kind.stages() - 1) happens("grown", level, first, null, null);
    }

    @Override
    protected void randomTick(BlockState s, ServerLevel level, BlockPos pos, RandomSource random) {
        if (part(s) > 0) return;
        if (!ripe(s) && level.getRawBrightness(pos, 0) >= kind.grows().light() && random.nextFloat() < kind.grows().chance()) grow(s, level, pos, 1);
        if (period() > 0 && !level.getBlockTicks().hasScheduledTick(pos, this)) level.scheduleTick(pos, this, period());        // land that is new never told us that we are there
    }

    //? if >=26.3
    //~ @Override
    //~ public boolean isValidBonemealTarget(LevelReader level, BlockPos pos, BlockState s, net.minecraft.world.level.block.BonemealSource from) {
    //~     return !ripe(s) && kind.grows().boneMeal();
    //~ }
    //~
    //~ @Override
    //~ public boolean isBonemealSuccess(Level level, RandomSource random, BlockPos pos, BlockState s, net.minecraft.world.level.block.BonemealSource from) {
    //~     return true;
    //~ }
    //~
    //~ @Override
    //~ public void performBonemeal(ServerLevel level, RandomSource random, BlockPos pos, BlockState s, net.minecraft.world.level.block.BonemealSource from) {
    //~     grow(s, level, pos, 1 + random.nextInt(2));
    //~ }
    //? else
    @Override
    public boolean isValidBonemealTarget(LevelReader level, BlockPos pos, BlockState s) {
        return !ripe(s) && kind.grows().boneMeal();
    }

    @Override
    public boolean isBonemealSuccess(Level level, RandomSource random, BlockPos pos, BlockState s) {
        return true;
    }

    @Override
    public void performBonemeal(ServerLevel level, RandomSource random, BlockPos pos, BlockState s) {
        grow(s, level, pos, 1 + random.nextInt(2));
    }
    //? end

    // ---- what happens to it ----

    /** Ticks between two looks at what it does "every" so often, or 0. */
    private int period() {
        return does().stream().filter(d -> d.event().equals("every")).mapToInt(OwnBlocks.Does::every).min().orElse(0);
    }

    @Override
    protected void onPlace(BlockState s, Level level, BlockPos pos, BlockState before, boolean moved) {
        if (level.isClientSide() || before.is(this) || part(s) > 0) return;
        if (period() > 0) level.scheduleTick(pos, this, period());
        if (kind.large() && !moved && cells(pos, s).entrySet().stream().anyMatch(c -> !level.getBlockState(c.getKey()).equals(c.getValue())))
            change(level, pos, before.getBlock() instanceof OwnBlock b && b.kind.large() && b.part(before) == 0 ? before : null, s);      // a command puts only this part down
    }

    @Override
    protected void tick(BlockState s, ServerLevel level, BlockPos pos, RandomSource random) {
        int period = period();
        if (period == 0) return;
        level.scheduleTick(pos, this, period);
        if (!level.hasNearbyAlivePlayer(pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5, 48)) return;
        long now = level.getGameTime();
        for (OwnBlocks.Does d : does()) if (d.event().equals("every") && now / d.every() != (now - period) / d.every() && may(d, level, null) && !go(d, level, pos, null, null)) return;
    }

    @Override
    protected InteractionResult useWithoutItem(BlockState s, Level level, BlockPos pos, Player p, BlockHitResult hit) {
        ItemStack stack = p.getMainHandItem();
        pos = first(s, pos);
        boolean mine = does().stream().anyMatch(d -> d.event().equals("used") && fits(d, stack) && (!(level instanceof ServerLevel here) || may(d, here, p)));
        if (!mine && kind.holds() == 0) return InteractionResult.PASS;
        if (level instanceof ServerLevel server) {
            if (mine) happens("used", server, pos, p, stack);
            else if (level.getBlockEntity(pos) instanceof Store chest) {
                if (chest.screen() == null) p.openMenu(chest);
                else if (chest.canOpen(p) && p instanceof net.minecraft.server.level.ServerPlayer who) Menus.show(who, chest.screen(), chest);
            }
        }
        return InteractionResult.SUCCESS;
    }

    private static boolean fits(OwnBlocks.Does d, ItemStack stack) {
        return d.item().none() || d.item().has(stack);
    }

    @Override
    public void setPlacedBy(Level level, BlockPos pos, BlockState s, LivingEntity who, ItemStack stack) {
        if (level instanceof ServerLevel server) happens("placed", server, pos, who, null);
    }

    @Override
    public BlockState playerWillDestroy(Level level, BlockPos pos, BlockState s, Player p) {
        if (level instanceof ServerLevel server) {
            BlockPos first = first(s, pos);
            happens("broken", server, first, p, null);
            // The other parts go after this one, and the first of them gives what the whole gives: not to who may not have it
            if (part(s) > 0 && (p.isCreative() || !p.hasCorrectToolForDrops(s)) && level.getBlockState(first).is(this)) level.setBlock(first, Blocks.AIR.defaultBlockState(), UPDATE_ALL | UPDATE_SUPPRESS_DROPS);
        }
        return super.playerWillDestroy(level, pos, s, p);
    }

    @Override
    public void stepOn(Level level, BlockPos pos, BlockState s, Entity who) {
        stepped(level, pos, who);
        super.stepOn(level, pos, s, who);
    }

    //? if >=1.21.10
    @Override
    protected void entityInside(BlockState s, Level level, BlockPos pos, Entity who, net.minecraft.world.entity.InsideBlockEffectApplier effects, boolean whole) {
        stepped(level, pos, who);
    }
    //? end
    //? if >=1.21.5 <1.21.10
    //~ @Override
    //~ protected void entityInside(BlockState s, Level level, BlockPos pos, Entity who, net.minecraft.world.entity.InsideBlockEffectApplier effects) {
    //~     stepped(level, pos, who);
    //~ }
    //? end
    //? if <1.21.5
    //~ @Override
    //~ protected void entityInside(BlockState s, Level level, BlockPos pos, Entity who) {
    //~     stepped(level, pos, who);
    //~ }
    //? end

    private void stepped(Level level, BlockPos pos, Entity who) {
        if (level instanceof ServerLevel server && who instanceof LivingEntity e && e.isAlive() && !e.isSpectator()) happens("stepped", server, first(level.getBlockState(pos).is(this) ? level.getBlockState(pos) : defaultBlockState(), pos), e, null);
    }

    private void happens(String event, ServerLevel level, BlockPos pos, LivingEntity who, ItemStack stack) {
        // Which ones hold is settled before the first one changes a number
        for (OwnBlocks.Does d : does().stream().filter(d -> d.event().equals(event) && (stack == null || fits(d, stack)) && may(d, level, who)).toList()) if (!go(d, level, pos, who, stack)) return;
    }

    private static boolean may(OwnBlocks.Does d, ServerLevel level, LivingEntity who) {
        return d.numbers().may(level.getServer(), who instanceof Player p ? p : null);
    }

    /** Returns whether the block is still there. */
    private boolean go(OwnBlocks.Does d, ServerLevel level, BlockPos pos, LivingEntity who, ItemStack stack) {
        Player by = who instanceof Player p ? p : null;
        int wait = d.event().equals("stepped") ? Math.max(STEP, d.cooldown()) : d.cooldown();
        long now = level.getGameTime();
        if (wait > 0) {
            String key = level.dimension() + " " + pos.asLong() + " " + does().indexOf(d);
            if (ready.size() > 4096) ready.values().removeIf(t -> t <= now);
            Long until = ready.get(key);
            if (until != null && until > now && until - now <= wait) return true;
            ready.put(key, now + wait);
        }
        if (d.chance() < 1 && level.getRandom().nextDouble() >= d.chance()) return true;
        BlockState here = level.getBlockState(pos);
        double top = !here.is(this) ? 1 : cells(pos, here).entrySet().stream().filter(c -> c.getKey().getX() == pos.getX() && c.getKey().getZ() == pos.getZ())
                .mapToDouble(c -> c.getKey().getY() - pos.getY() + shapes.get(c.getValue()).max(Direction.Axis.Y)).max().orElse(1);
        Vec3 middle = Vec3.atBottomCenterOf(pos).add(0, top, 0);
        Vec3 way = who == null ? new Vec3(0, 1, 0) : who.position().subtract(Vec3.atBottomCenterOf(pos)).multiply(1, 0, 1);
        Deed.Aim aim = new Deed.Aim(middle, new Vec3(0, 1, 0), who);
        d.deed().run(null, level, aim, new Deed.Aim(middle, way.lengthSqr() < 1e-4 ? new Vec3(0, 0, -1) : way.normalize(), null), null);
        d.numbers().run(level.getServer(), by);
        if (stack != null && who instanceof Player p) {
            if ("consume".equals(d.use())) stack.consume(1, p);
            else if ("wear".equals(d.use())) stack.hurtAndBreak(1, p, EquipmentSlot.MAINHAND);
        }
        if (d.drop() != null && level.getRandom().nextDouble() < d.drop().get(3).getAsDouble()) {
            int least = d.drop().get(1).getAsInt(), most = d.drop().get(2).getAsInt();
            popResource(level, pos.above(), item(d.drop().get(0).getAsString(), least + level.getRandom().nextInt(most - least + 1), level));
        }
        if (d.become() == null) return true;
        Block other = Names.value(BuiltInRegistries.BLOCK, d.become(), "block");
        if (other == null || !here.is(this)) return true;
        BlockState next = other.defaultBlockState();
        for (Property<?> same : here.getProperties()) if (next.hasProperty(same) && same != stagesOrNull() && !same.getName().equals("part")) next = copy(here, next, same);
        if (kind.large() || other instanceof OwnBlock o && o.kind.large()) return !change(level, pos, here, next);
        level.setBlock(pos, next, 3);
        return false;
    }

    private Property<?> stagesOrNull() {
        return kind.stages() > 1 ? stages(kind) : null;
    }

    private static <T extends Comparable<T>> BlockState copy(BlockState from, BlockState to, Property<T> what) {
        return to.setValue(what, from.getValue(what));
    }

    static ItemStack item(String id, int count, Level level) {
        ItemStack own = OwnItems.stack(Identifier.parse(id), count, level.registryAccess());
        if (!own.isEmpty()) return own;
        var item = Names.value(BuiltInRegistries.ITEM, Identifier.parse(id), "item");
        return item == null ? ItemStack.EMPTY : new ItemStack(item, count);
    }

    static void sound(Level level, Player p, BlockPos pos, BlockState s) {
        //? if >=26.4
        //~ var all = s.getSounds(level);
        //~ all.placeSound().ifPresent(one -> level.playSound(p, pos, one.value(), SoundSource.BLOCKS, (all.volume() + 1) / 2, all.pitch() * 0.8f));
        //? else
        var all = s.getSoundType();
        level.playSound(p, pos, all.getPlaceSound(), SoundSource.BLOCKS, (all.getVolume() + 1) / 2, all.getPitch() * 0.8f);
        //? end
    }

    /** One with room for items. */
    static final class Holding extends OwnBlock implements EntityBlock {
        Holding(OwnBlocks.Kind kind, Properties p) {
            super(kind, p);
        }

        @Override
        public BlockEntity newBlockEntity(BlockPos pos, BlockState s) {
            return super.part(s) > 0 ? null : new Store(pos, s);
        }

        @Override
        public <T extends BlockEntity> BlockEntityTicker<T> getTicker(Level level, BlockState s, BlockEntityType<T> type) {
            return level.isClientSide() || kind.makes().isEmpty() ? null : (l, pos, state, e) -> {
                if (e instanceof Store chest) chest.work((ServerLevel) l, pos, state);
            };
        }

        //? if <1.21.5
        //~ @Override
        //~ protected void onRemove(BlockState s, Level level, BlockPos pos, BlockState next, boolean moved) {
        //~     net.minecraft.world.Containers.dropContentsOnDestroy(s, next, level, pos);
        //~     super.onRemove(s, level, pos, next, moved);
        //~ }
        //? end
    }
}
