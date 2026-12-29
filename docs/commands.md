# Commands in the game

For operators, in the game or with `mcfa lab cmd`:

```
/summon my_mod:wolf
/mcfa list                                   entities and their clips
/mcfa play @e[type=my_mod:wolf] bite         play a clip
/mcfa pose @e[type=my_mod:wolf] bite 0.35    freeze a clip at a moment
/mcfa effect my_mod:blast ~ ~ ~5 1.5         play an effect at a place, at a scale; it goes where you look, and up from the console
/mcfa effect my_mod:zap ~ ~1 ~ to ~ ~1 ~9    an effect with a line, from here to there
/mcfa release @a                             end the scene, camera, lock, fade and hidden HUD of these players at once
/mcfa sound my_mod:thunder ~ ~ ~80 1         a sound at a place, as an effect plays it: `playsound` does not know what it is like from far
/mcfa go @e[type=my_mod:wolf] 10 -60 4       walk, fly or swim there
/mcfa variant @e[type=my_mod:wolf] black      one of its variants; "own" is the model itself
/mcfa choose 1                                in a conversation: the first choice, as if you clicked on it
/mcfa talk @e[type=my_mod:peddler,limit=1] work      open that page of its conversation for yourself; without a page the first one, and "shop" is its shop
/mcfa home @e[type=my_mod:wolf] 10 -60 4     give it another home, or without a place: here (behavior.home)
/mcfa number @e[type=my_mod:wolf] fed 3      show or change a number that it remembers; "player.x" is about you
/mcfa score score.my_mod.tasks 3             show or change a number of yourself, your team (team.) or the server (world.)
/mcfa inflict @s my_mod:frostbite 30 2       a status effect of a mod, for 30 seconds at level 2; 0 seconds takes it away, and without a name it says what they have
/mcfa music my_mod:night @a                   plays music of a mod above all other, until /mcfa music stop @a
/mcfa menu my_mod:shop @a                     opens a screen of a mod, for you or for others
/mcfa attack @e[type=my_mod:wolf] bite       one of its attacks, right now and from where it stands; on the nearest player, or on who you name after it
/mcfa mind @e[type=my_mod:wolf] false        its mind rests: it does only what a command says. `true` gives it its will back
/mcfa fly @e[type=my_mod:wolf] up            take off (down: land), for creatures with fly()
/mcfa fog place pond my_mod:swamp -20 60 -20 20 72 20    a fog zone between two corners (also: list, remove pond)
/mcfa ambient place vent my_mod:dust ~ ~ ~   an effect that goes on there (also: list, remove vent); out of the ground when that place is in a block
/mcfa items                                  a chest with one of every item and creature, to take from
/mcfa give my_mod:wolf @s                    the item that puts one in the world
/mcfa give my_mod:sword @s 1 weapon.mainhand an item in that slot: hotbar.0, inventory.5, armor.head, weapon.offhand
/mcfa structure my_mod:hut ~ ~-1 ~ 90        a plan, with its own (0, 0, 0) at that place and turned that much
/mcfa wild my_mod:wolf                       where it appears by itself, and whether it can here
/mcfa place my_mod:lamp                      put one down on the blocks, facing you; /mcfa remove takes the nearest away
/mcfa physics @e[type=my_mod:rock] bounce 0.4    change how it bounces, slides or weighs; without a number: show it
/mcfa push @e[type=my_mod:rock] 0 8 0        a blow, in blocks per second
/mcfa status                                 lights, light changes per tick, bodies, rubble, fog zones and ambient effects in this world
/mcfa flag @e[type=my_mod:wolf] saddled true inspect or toggle a flag: bones, lights and effects follow it
```

The Java of another mod does the same without commands: [in a mod of your own](integrate.md).
