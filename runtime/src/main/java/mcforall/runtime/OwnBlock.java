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
    private static final Map<Integer, IntegerProperty> STAGES = new HashMap<>();
    private static final int STEP = 10;                    // ticks before somebody who stands on it counts again
    private static OwnBlocks.Kind making;                  // the game asks for the states before our own fields are there

    public OwnBlocks.Kind kind;                            // changes only in the lab, see Live
    private final VoxelShape[][] shapes;                   // per stage, for each side that its front can look to
    private final Map<String, Long> ready = new HashMap<>();
    private List<OwnBlocks.Does> does;

    OwnBlock(OwnBlocks.Kind kind, Properties p) {
        super(p);
        this.kind = kind;
        shapes = new VoxelShape[kind.stages()][4];
        for (int i = 0; i < kind.stages(); i++) for (int side = 0; side < 4; side++) shapes[i][side] = shape(kind.boxes().get(i), side);
        BlockState s = defaultBlockState();
        if (kind.turns()) s = s.setValue(FACING, Direction.NORTH);
        if (kind.stages() > 1) s = s.setValue(stages(kind), 0);
        if (watchesPower(kind)) s = s.setValue(POWERED, false);
        registerDefaultState(s);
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

    /** "" when it has no front. */
    public String side(BlockState s) {
        return kind.turns() ? s.getValue(FACING).getSerializedName() : "";
    }

    BlockState at(BlockState s, int stage) {
        return s.setValue(stages(kind), stage);
    }

    private static boolean watchesPower(OwnBlocks.Kind k) {
        return k.does().stream().map(d -> Deed.text(d, "event")).anyMatch(e -> e.equals("powered") || e.equals("unpowered"));
    }

    /** The names of items are only known when all mods are loaded, so this is read when it is needed. */
    private List<OwnBlocks.Does> does() {
        if (does == null) does = kind.does().stream().map(OwnBlocks::does).toList();
        return does;
    }

    /** From now on it does and makes what this says. */
    void now(OwnBlocks.Kind k) {
        kind = kind.with(k.makes(), k.does());
        does = null;
    }

    private static VoxelShape shape(double[][] boxes, int side) {
        VoxelShape all = Shapes.empty();
        for (double[] box : boxes) {
            double[] b = OwnBlocks.Kind.turned(box, side);
            all = Shapes.or(all, Shapes.box(b[0], b[1], b[2], b[3], b[4], b[5]));
        }
        return all.optimize();
    }

    @Override
    protected void createBlockStateDefinition(StateDefinition.Builder<Block, BlockState> states) {
        if (making.turns()) states.add(FACING);
        if (making.stages() > 1) states.add(stages(making));
        if (watchesPower(making)) states.add(POWERED);
    }

    @Override
    protected VoxelShape getShape(BlockState s, BlockGetter level, BlockPos pos, CollisionContext who) {
        return shapes[stage(s)][kind.turns() ? switch (s.getValue(FACING)) { case EAST -> 1; case SOUTH -> 2; case WEST -> 3; default -> 0; } : 0];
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
        return watchesPower(kind) ? s.setValue(POWERED, c.getLevel().hasNeighborSignal(c.getClickedPos())) : s;
    }

    @Override
    protected BlockState rotate(BlockState s, Rotation turn) {
        return kind.turns() ? s.setValue(FACING, turn.rotate(s.getValue(FACING))) : s;
    }

    @Override
    protected BlockState mirror(BlockState s, Mirror mirror) {
        return kind.turns() ? rotate(s, mirror.getRotation(s.getValue(FACING))) : s;
    }

    @Override
    protected boolean canSurvive(BlockState s, LevelReader level, BlockPos pos) {
        if (kind.ground().isEmpty()) return true;
        BlockState below = level.getBlockState(pos.below());
        for (String n : kind.ground()) {
            if (n.startsWith("#") ? below.is(TagKey.create(Registries.BLOCK, Identifier.parse(n.substring(1)))) : BuiltInRegistries.BLOCK.getKey(below.getBlock()).toString().equals(n)) return true;
        }
        return false;
    }

    //? if >=1.21.3
    @Override
    protected BlockState updateShape(BlockState s, LevelReader level, net.minecraft.world.level.ScheduledTickAccess ticks, BlockPos pos, Direction side, BlockPos other, BlockState next, RandomSource random) {
        return s.canSurvive(level, pos) ? s : Blocks.AIR.defaultBlockState();
    }

    @Override
    protected void neighborChanged(BlockState s, Level level, BlockPos pos, Block from, net.minecraft.world.level.redstone.Orientation way, boolean moved) {
        power(s, level, pos);
    }
    //? else
    //~ @Override
    //~ protected BlockState updateShape(BlockState s, Direction side, BlockState next, net.minecraft.world.level.LevelAccessor level, BlockPos pos, BlockPos other) {
    //~     return s.canSurvive(level, pos) ? s : Blocks.AIR.defaultBlockState();
    //~ }
    //~
    //~ @Override
    //~ protected void neighborChanged(BlockState s, Level level, BlockPos pos, Block from, BlockPos other, boolean moved) {
    //~     power(s, level, pos);
    //~ }
    //? end

    private void power(BlockState s, Level level, BlockPos pos) {
        if (!(level instanceof ServerLevel server) || !watchesPower(kind) || level.hasNeighborSignal(pos) == s.getValue(POWERED)) return;
        boolean now = !s.getValue(POWERED);
        level.setBlock(pos, s.setValue(POWERED, now), 3);
        happens(now ? "powered" : "unpowered", server, pos, null, null);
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
        level.setBlock(pos, at(s, next), 2);
        if (next == kind.stages() - 1) happens("grown", level, pos, null, null);
    }

    @Override
    protected void randomTick(BlockState s, ServerLevel level, BlockPos pos, RandomSource random) {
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
        if (!level.isClientSide() && !before.is(this) && period() > 0) level.scheduleTick(pos, this, period());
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
        boolean mine = does().stream().anyMatch(d -> d.event().equals("used") && fits(d, stack) && (!(level instanceof ServerLevel here) || may(d, here, p)));
        if (!mine && kind.holds() == 0) return InteractionResult.PASS;
        if (level instanceof ServerLevel server) {
            if (mine) happens("used", server, pos, p, stack);
            else if (level.getBlockEntity(pos) instanceof Store chest) p.openMenu(chest);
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
        if (level instanceof ServerLevel server) happens("broken", server, pos, p, null);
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
        if (level instanceof ServerLevel server && who instanceof LivingEntity e && e.isAlive() && !e.isSpectator()) happens("stepped", server, pos, e, null);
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
        double top = here.is(this) ? getShape(here, level, pos, CollisionContext.empty()).max(Direction.Axis.Y) : 1;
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
        for (Property<?> same : here.getProperties()) if (next.hasProperty(same) && same != stagesOrNull()) next = copy(here, next, same);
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
            return new Store(pos, s);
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
