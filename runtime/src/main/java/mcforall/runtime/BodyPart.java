package mcforall.runtime;

import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.game.ClientGamePacketListener;
import net.minecraft.network.syncher.SynchedEntityData;
import net.minecraft.server.level.ServerEntity;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityDimensions;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

/**
 * One hitbox of a creature that follows a bone, such as its head. It exists on the server and on Java clients with the
 * same number, so hitting it works; it is never sent or saved. Damage goes to the creature, times {@code damage}.
 */
public final class BodyPart extends Entity implements Cells.Member {
    public final CarriedMob parent;
    public final String name;
    public final float damage;
    final EntityDefinition.Part shape;
    private EntityDimensions size;
    private float scale = 1;
    private final Cells.Place place = new Cells.Place() {};
    private Vec3 lean = Vec3.ZERO, tipped = Vec3.ZERO;

    BodyPart(CarriedMob parent, EntityDefinition.Part shape, int index) {
        super(parent.getType(), parent.level());
        this.parent = parent;
        this.shape = shape;
        this.name = shape.name();
        this.damage = shape.damage();
        this.size = EntityDimensions.scalable(shape.width(), shape.height());
        setId(id(parent.getId(), index));
        refreshDimensions();
    }

    @Override
    public Cells.Place place() {
        return place;
    }

    /** As large as the creature is. */
    void fit(float scale) {
        if (scale == this.scale) return;
        this.scale = scale;
        size = EntityDimensions.scalable(shape.width() * scale, shape.height() * scale);
        refreshDimensions();
    }

    /** How far the lean of the whole body moves it now. */
    void leans(Vec3 by) {
        tipped = by.subtract(lean);
        lean = by;
    }

    /** The part of its last step that comes from the body that leans or gives way, which is no speed to hit somebody with. */
    public Vec3 tipped() {
        return tipped;
    }

    /** Below zero, where vanilla never gives out numbers. */
    static int id(int parent, int index) {
        return -(parent * 64 + index + 1);
    }

    @Override
    public EntityDimensions getDimensions(net.minecraft.world.entity.Pose pose) {
        return size;
    }

    @Override
    public boolean isPickable() {
        return true;
    }

    @Override
    public boolean hurtServer(ServerLevel level, DamageSource source, float amount) {
        return !isInvulnerableToBase(source) && parent.hurtPart(level, this, source, amount);
    }

    /** Using an item on a part, or climbing on, is the same as on the creature. */
    @Override
    //? if >=26.1
    public net.minecraft.world.InteractionResult interact(net.minecraft.world.entity.player.Player player, net.minecraft.world.InteractionHand hand,
                                                          net.minecraft.world.phys.Vec3 at) {
        return parent.interact(player, hand, at);
    //? else
    //~ public net.minecraft.world.InteractionResult interact(net.minecraft.world.entity.player.Player player, net.minecraft.world.InteractionHand hand) {
        //~ return parent.interact(player, hand);
    //? end
    }

    //? if <26.4
    @Override
    public boolean is(Entity other) {
        return this == other || parent == other;
    }
    //? end

    @Override
    public ItemStack getPickResult() {
        return parent.getPickResult();
    }

    @Override
    public boolean shouldBeSaved() {
        return false;
    }

    @Override
    public Packet<ClientGamePacketListener> getAddEntityPacket(ServerEntity tracker) {
        throw new UnsupportedOperationException("a body part is never sent");
    }

    @Override
    protected void defineSynchedData(SynchedEntityData.Builder builder) {}

    @Override
    protected void readAdditionalSaveData(ValueInput in) {}

    @Override
    protected void addAdditionalSaveData(ValueOutput out) {}
}
