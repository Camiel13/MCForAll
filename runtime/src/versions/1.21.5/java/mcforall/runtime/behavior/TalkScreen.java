package mcforall.runtime.behavior;

import net.minecraft.ChatFormatting;
import net.minecraft.core.component.DataComponents;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.SimpleMenuProvider;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.inventory.ClickType;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.ItemLore;

import java.util.ArrayList;
import java.util.List;

/** See the newest version of this file. Here a page is a chest that nothing can be taken from: the text is a book on top, and the choices are papers below it. */
public final class TalkScreen {
    private static final int LINE = 44, ROWS = 3, FIRST = 9;

    private TalkScreen() {}

    static void open(ServerPlayer p, Component title, Component text, List<Component> choices, int token) {
        SimpleContainer chest = new SimpleContainer(ROWS * 9);
        List<String> lines = lines(text.getString());
        ItemStack book = new ItemStack(Items.WRITTEN_BOOK);
        book.set(DataComponents.CUSTOM_NAME, plain(lines.get(0)));
        book.set(DataComponents.LORE, new ItemLore(lines.stream().skip(1).map(TalkScreen::plain).toList()));
        chest.setItem(4, book);
        int row = Math.min(choices.size(), 9), from = FIRST + (9 - row) / 2;
        for (int i = 0; i < choices.size(); i++) {
            ItemStack paper = new ItemStack(Items.PAPER, i + 1);
            paper.set(DataComponents.CUSTOM_NAME, choices.get(i).copy().withStyle(s -> s.withItalic(false)));
            chest.setItem(from + i, paper);
        }
        p.openMenu(new SimpleMenuProvider((id, inventory, who) -> new Pages(id, inventory, chest, from, choices.size(), token), title));
    }

    private static Component plain(String line) {
        return Component.literal(line).withStyle(s -> s.withItalic(false).withColor(ChatFormatting.WHITE));
    }

    private static List<String> lines(String text) {
        List<String> out = new ArrayList<>();
        for (String part : text.split("\n")) {
            StringBuilder line = new StringBuilder();
            for (String word : part.split(" ")) {
                if (!line.isEmpty() && line.length() + word.length() >= LINE) {
                    out.add(line.toString());
                    line.setLength(0);
                }
                line.append(line.isEmpty() ? "" : " ").append(word);
            }
            out.add(line.toString());
        }
        return out;
    }

    private static final class Pages extends ChestMenu {
        private final int from, count, token;

        Pages(int id, Inventory inventory, SimpleContainer chest, int from, int count, int token) {
            super(MenuType.GENERIC_9x3, id, inventory, chest, ROWS);
            this.from = from;
            this.count = count;
            this.token = token;
        }

        @Override
        public void clicked(int slot, int button, ClickType type, Player who) {
            int choice = slot - from;
            if (choice < 0 || choice >= count || !(who instanceof ServerPlayer p)) {
                sendAllDataToRemote();
                return;
            }
            p.closeContainer();
            Talk.chosen(p, token, choice);
        }

        @Override
        public ItemStack quickMoveStack(Player who, int slot) {
            return ItemStack.EMPTY;
        }
    }
}
