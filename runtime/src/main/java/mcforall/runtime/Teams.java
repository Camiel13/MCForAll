package mcforall.runtime;

import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.scores.PlayerTeam;
import net.minecraft.world.scores.Scoreboard;
//? if >=26.2
import net.minecraft.world.scores.TeamColor;
//? end

import java.util.List;
import java.util.Optional;

/** The teams of the game, for {@code rule.on(team=...)}. Somebody's name gets the color of their team, and those of one team cannot hurt each other. */
final class Teams {
    private Teams() {}

    /** {@code names}: "my_mod.red", or some of them: the smallest one. "none": out of the team, if it is one of this kind. */
    static void join(MinecraftServer server, ServerPlayer p, List<String> names) {
        Scoreboard all = server.getScoreboard();
        String me = p.getScoreboardName();
        PlayerTeam now = all.getPlayersTeam(me);
        if (names.getFirst().equals("none")) {
            if (now != null) all.removePlayerFromTeam(me);
            return;
        }
        if (now != null && names.contains(now.getName())) return;
        PlayerTeam least = null;
        for (String name : names) {
            PlayerTeam team = made(all, name);
            if (least == null || here(server, team) < here(server, least)) least = team;
        }
        all.addPlayerToTeam(me, least);
    }

    /** Those who are not on the server do not count. */
    private static long here(MinecraftServer server, PlayerTeam team) {
        return server.getPlayerList().getPlayers().stream().filter(p -> p.getTeam() == team).count();
    }

    private static PlayerTeam made(Scoreboard all, String name) {
        PlayerTeam team = all.getPlayerTeam(name);
        if (team != null) return team;
        team = all.addPlayerTeam(name);
        String own = name.substring(name.indexOf('.') + 1);
        team.setDisplayName(Component.literal(Character.toUpperCase(own.charAt(0)) + own.substring(1).replace('_', ' ')));
        team.setAllowFriendlyFire(false);
        //? if >=26.2
        TeamColor color = TeamColor.byName(own);
        if (color != null) team.setColor(Optional.of(color));
        //? else
        //~ net.minecraft.ChatFormatting color = net.minecraft.ChatFormatting.getByName(own);
        //~ if (color != null && color.isColor()) team.setColor(color);
        //? end
        return team;
    }
}
