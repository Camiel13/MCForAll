package mcforall.runtime.fx;

import com.mojang.math.Transformation;
import net.minecraft.core.BlockPos;
import net.minecraft.core.particles.BlockParticleOption;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundSource;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.Display;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.level.block.RenderShape;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;
import org.joml.Quaternionf;
import org.joml.Vector3f;

import java.util.ArrayList;
import java.util.List;

/**
 * A piece of a block that flies away, tumbles, bounces and lies still, in any size. Java players, with or without the mod,
 * see a block display that turns with its {@link RigidBody}; Bedrock players see a {@link BedrockRubble} in its place. It is
 * only for the eye: it never becomes a block, drops nothing and is not saved.
 */
public final class Rubble extends Display.BlockDisplay {
    private static final int SMOOTH = 2, SHRINKS = 10;       // ticks
    private static final double LOUD = 3;                    // blocks per second: a softer touch makes no dust

    private final RigidBody body;
    private final BlockState state;
    private final boolean dust;
    private int left, puffs = 3;
    private boolean shown;

    private Rubble(ServerLevel level, BlockState state, RigidBody body, Part.Rubble r, int ticks) {
        super(EntityTypes.BLOCK_DISPLAY, level);
        this.state = state;
        this.body = body;
        this.dust = r.dust();
        this.left = ticks;
        body.bounce = r.material().bounce();
        body.friction = r.material().friction();
        body.density = r.material().density();
        setBlockState(state);
        setPosRotInterpolationDuration(SMOOTH);
        setTransformationInterpolationDuration(SMOOTH);
    }

    /** Throw pieces of the blocks around a place into the air. Nothing is taken away there. {@code forward}: the middle of where they go. */
    public static void scatter(ServerLevel level, Part.Rubble r, Vec3 at, Vec3 forward, float scale) {
        RandomSource random = level.getRandom();
        List<BlockState> found = blocks(level, r, at);
        if (found.isEmpty()) return;                          // up in the air there is nothing to break
        Vec3 way = forward.lengthSqr() < 1e-6 ? new Vec3(0, 1, 0) : forward.normalize();
        Vec3 side = Math.abs(way.y) > 0.99 ? new Vec3(1, 0, 0) : new Vec3(0, 1, 0).cross(way).normalize(), up = way.cross(side);
        boolean bedrock = level.players().stream().anyMatch(p -> p.distanceToSqr(at) < 96 * 96 && Effects.other().knows(p));
        for (int i = 0; i < r.count(); i++) {
            float size = (r.size()[0] + (r.size()[1] - r.size()[0]) * random.nextFloat()) * (float) Math.sqrt(scale);
            RigidBody b = RigidBody.box(size * rough(r, random), size * rough(r, random), size * rough(r, random));
            double a = random.nextDouble() * Math.PI * 2, cos = 1 - random.nextDouble() * (1 - Math.cos(Math.toRadians(r.spread()))), sin = Math.sqrt(Math.max(0, 1 - cos * cos));
            Vec3 go = way.scale(cos).add(side.scale(Math.cos(a) * sin)).add(up.scale(Math.sin(a) * sin));
            double speed = r.speed() * Math.sqrt(scale) * (0.55 + 0.75 * random.nextDouble());
            double out = 0.2 + size * 0.5 + random.nextDouble() * 0.4 * scale;
            Vec3 start = at.add(go.x * out, Math.max(go.y * out, 0) + 0.1, go.z * out);
            if (!level.getBlockState(BlockPos.containing(start)).getCollisionShape(level, BlockPos.containing(start)).isEmpty()) {
                start = new Vec3(at.x, Math.floor(at.y) + 1 + b.radius(), at.z);
            }
            b.at.set(start.x, start.y, start.z);
            b.velocity.set(go.x * speed, go.y * speed, go.z * speed);
            b.turn.rotationXYZ(random.nextDouble() * 6.3, random.nextDouble() * 6.3, random.nextDouble() * 6.3);
            // It turns the way it goes, and a little of every other way
            double spin = Math.toRadians(r.spin()) * (0.4 + 0.6 * random.nextDouble());
            b.spin.set(go.z + random.nextGaussian() * 0.5, random.nextGaussian() * 0.5, -go.x + random.nextGaussian() * 0.5);
            if (b.spin.lengthSquared() > 1e-6) b.spin.normalize(spin);
            BlockState state = found.get(random.nextInt(found.size()));
            Rubble piece = new Rubble(level, state, b, r, Math.max(SHRINKS + 1, Math.round(r.life() * 20 * (0.7f + 0.3f * random.nextFloat()))));
            piece.show(1f);
            Bodies.add(level, piece);
            level.addFreshEntity(piece);
            if (bedrock) level.addFreshEntity(new BedrockRubble(level, state, piece, size));
        }
    }

    private static float rough(Part.Rubble r, RandomSource random) {
        return 1 - r.rough() * random.nextFloat();
    }

    /** The block of the effect, or whole blocks from around the place; none when there are none. */
    private static List<BlockState> blocks(ServerLevel level, Part.Rubble r, Vec3 at) {
        List<BlockState> found = new ArrayList<>();
        if (r.block() != null) {
            found.add(BuiltInRegistries.BLOCK.getValue(Part.id(r.block())).defaultBlockState());
            return found;
        }
        around(level, at, 2, found);
        if (found.isEmpty()) around(level, at, 5, found);       // the hole that a blast just made, or the ground under something that hangs low
        return found;
    }

    /** What could break within so many blocks, and nothing that is not there. */
    private static void around(ServerLevel level, Vec3 at, int far, List<BlockState> found) {
        BlockPos middle = BlockPos.containing(at);
        for (BlockPos pos : BlockPos.betweenClosed(middle.offset(-far, -far, -far), middle.offset(far, far - 1, far))) {
            BlockState s = level.getBlockState(pos);
            float hard = s.getDestroySpeed(level, pos);
            if (hard >= 0 && hard < 60 && s.getRenderShape() == RenderShape.MODEL && !s.hasBlockEntity() && s.isCollisionShapeFullBlock(level, pos)) found.add(s);
        }
    }

    /** Where it is and how it lies. A block display turns around a corner, so it moves along to turn around its middle. The
     *  entity itself is a little above it, because the game takes the light from there and a flat piece lies in the ground's. */
    private void show(float size) {
        shown = true;
        double above = body.radius() + 0.1;
        setPos(body.at.x, body.at.y + above, body.at.z);
        Quaternionf q = new Quaternionf(body.turn);
        Vector3f scale = new Vector3f((float) body.hx * 2, (float) body.hy * 2, (float) body.hz * 2).mul(size);
        setTransformationInterpolationDelay(0);
        setTransformation(new Transformation(q.transform(new Vector3f(scale).mul(-0.5f)).sub(0, (float) above, 0), q, scale, new Quaternionf()));
    }

    @Override
    public void tick() {
        if (!(level() instanceof ServerLevel level)) return;
        if (--left <= 0 || getY() < level.getMinY() - 8) {
            discard();
            return;
        }
        if (left == SHRINKS) {
            setTransformationInterpolationDuration(SHRINKS);
            show(0.01f);
            return;
        }
        if (left < SHRINKS) return;
        boolean slept = body.asleep();
        if (slept && left % 20 == 0 && Bodies.world(level).solid(getBoundingBox().move(0, -body.radius() - 0.1, 0).inflate(body.radius() + 0.1)).isEmpty()) body.wake(); // its ground is gone
        if (body.asleep() && shown) return;
        body.tick(0.05, Bodies.world(level));
        if (!body.asleep() || !slept || !shown) show(1f);
        if (!level.isPositionEntityTicking(blockPosition())) {        // thrown to where the game stands still: it would hang there for as long as that lasts
            discard();
            return;
        }
        if (dust && puffs > 0 && body.hit() > LOUD) {
            puffs--;
            touch(level);
        }
    }

    private void touch(ServerLevel level) {
        double size = Math.cbrt(body.hx * body.hy * body.hz) * 2;
        Vec3 at = body.hitAt();
        level.sendParticles(new BlockParticleOption(ParticleTypes.BLOCK, state), at.x, at.y + 0.05, at.z, 2 + (int) (size * 8), size * 0.3, 0.02, size * 0.3, 0.05);
        if (!Bodies.mayKnock(level)) return;
        //? if >=26.4
        //~ var sound = state.getSounds(level).hitSound().orElse(null);
        //~ if (sound == null) return;
        //? else
        var sound = state.getSoundType().getHitSound();
        //? end
        level.playSound(null, at.x, at.y, at.z, sound, SoundSource.BLOCKS, (float) Math.min(1, size * body.hit() * 0.12), (float) Math.clamp(1.5 - size * 0.8, 0.6, 1.5));
    }

    RigidBody body() {
        return body;
    }

    /** How much of its size is left: it shrinks away at the end. */
    float showing() {
        return Math.clamp(left / (float) SHRINKS, 0.01f, 1f);
    }

    @Override
    public boolean broadcastToPlayer(ServerPlayer player) {
        return !Effects.other().knows(player);
    }

    @Override
    public boolean shouldBeSaved() {
        return false;
    }
}
