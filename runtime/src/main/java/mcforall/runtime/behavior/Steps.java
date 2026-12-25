package mcforall.runtime.behavior;

import mcforall.runtime.CarriedMob;
import net.minecraft.util.Mth;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.control.MoveControl;

/**
 * How it puts its feet. The game turns whatever walks up to 90 degrees in one tick, at full speed; here it turns as fast as something of its size can, and goes slower for as long as it
 * looks another way, so that it does not run circles around the place where it wants to be. It can also step aside while it keeps looking at somebody.
 */
//? if >=26.2
public final class Steps extends MoveControl<CarriedMob> {
//? else
//~ public final class Steps extends MoveControl {
//? end
    private final CarriedMob self;
    private float ahead, aside, yaw;
    private double pace;
    private int left;

    public Steps(CarriedMob mob) {
        super(mob);
        self = mob;
    }

    /** Step this much ahead and to its left, both -1 to 1, and turn to {@code yaw}. Has to be said again every few ticks. */
    void step(double ahead, double aside, double speed, float yaw) {
        this.ahead = (float) ahead;
        this.aside = (float) aside;
        this.yaw = yaw;
        pace = speed;
        left = 3;
        operation = Operation.WAIT;
    }

    /** No longer aside. */
    void still() {
        if (left > 0) self.setXxa(0);
        left = 0;
    }

    /** Degrees to turn in this tick when it still has {@code off} to go and turned {@code before} in the last one. */
    public static float turn(float off, float before, float most) {
        if (Math.abs(off) < 0.5f) return off;              // it is there: it does not swing past it
        if (Math.abs(off) > 120 && before * off < 0) off = Math.copySign(180, before);
        float now = Mth.approach(before, Math.clamp(off, -most, most), Math.max(1.5f, most * 0.45f));
        return now * off > 0 && Math.abs(now) > Math.abs(off) ? off : now;
    }

    @Override
    public void tick() {
        if (left > 0) {
            float speed = (float) (pace * self.getAttributeValue(Attributes.MOVEMENT_SPEED));
            self.setYRot(self.steer(self.getYRot(), yaw, self.turning()));
            if (ahead > 0 && aside == 0) speed *= along(Mth.wrapDegrees(yaw - self.getYRot()));
            self.setSpeed(speed);
            self.setZza(ahead * speed);
            self.setXxa(aside * speed);
            if (--left == 0) {
                self.setZza(0);
                self.setXxa(0);
            }
            return;
        }
        boolean goes = operation == Operation.MOVE_TO;
        super.tick();
        if (!goes) return;
        double x = wantedX - self.getX(), z = wantedZ - self.getZ();
        if (x * x + z * z < 0.01) return;
        float off = Math.abs(Mth.wrapDegrees((float) Math.toDegrees(Math.atan2(-x, z)) - self.getYRot()));
        self.setSpeed(self.getSpeed() * along(off));
    }

    /** The part of its speed that it keeps while it has so many degrees to turn. */
    private static float along(float off) {
        return Math.clamp(1.2f - Math.abs(off) / 75f, 0.12f, 1f);
    }

    @Override
    protected float rotlerp(float from, float to, float most) {
        return Mth.wrapDegrees(self.steer(from, to, Math.min(most, self.turning())));
    }
}
