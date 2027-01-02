// A program that joins the lab as a Bedrock player and checks what it receives. It cannot show how it looks.
// Started by bot.py with one argument, a JSON file:
//   {"packs": [paths], "port": 19142, "version": "1.26.70", "mcfa": [command, ...], "ground": -60, "viewer": name,
//    "entities": [{"id", "title", "width", "height", "clip", "hurt", "bar", "when", "talk", "shop"}], "effects": [ids],
//    "screens": [{"id", "kinds", "lasts"}], "fogs": [ids], "words": [{"kind", "text", "before", "when"}]}
const { createHash } = require('crypto')
const { execFileSync } = require('child_process')
const fs = require('fs')
const { Client } = require('bedrock-protocol')

const spec = JSON.parse(fs.readFileSync(process.argv[2]))
// The library thinks that a camera fade always has its times and its color. Both may be left out, and a byte says so.
const camera = require('minecraft-data')('bedrock_' + spec.version).protocol.types.packet_camera_instruction[1]
const f32 = name => ({ name, type: 'lf32' })
camera.find(x => x.name === 'fade').type = ['option', ['container', [
  { name: 'time', type: ['option', ['container', [f32('fade_in'), f32('hold'), f32('fade_out')]]] }, { name: 'color', type: ['option', 'vec3f'] }]]]
const cmd = (...c) => execFileSync(spec.mcfa[0], [...spec.mcfa.slice(1), 'lab', 'cmd', ...c], { encoding: 'utf8' }).trim()
const sha = b => createHash('sha256').update(b).digest('hex')
const G = spec.ground, ME = `@a[name=!${spec.viewer}]`     // Floodgate puts a dot before its name
const ONE = ME.replace(']', ',limit=1]')                       // for commands that take one entity
let failed = 0
const show = (what, ok, detail = '') => { if (!ok) failed++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${detail === '' ? '' : ': ' + detail}`) }
const plain = v => JSON.stringify(v, (k, x) => typeof x === 'bigint' ? Number(x) : x)
const until = (name, what, test = () => true, ms = 30000) => new Promise((resolve, reject) => {
  const timer = setTimeout(() => { client.off(name, on); reject(new Error(`no ${what} within ${ms / 1000}s`)) }, ms)
  function on (p) { if (test(p)) { clearTimeout(timer); client.off(name, on); resolve(p) } }
  client.on(name, on)
})
const wait = ms => new Promise(resolve => setTimeout(resolve, ms))
// One check: true when the packet comes, false when it does not
const comes = (what, promise, detail = () => '') => promise.then(p => { show(what, true, detail(p)); return p }, e => { show(what, false, e.message); return null })

const client = new Client({ host: '127.0.0.1', port: spec.port, username: 'BedrockBot', offline: true, skipPing: true, transport: 'raknet',
  raknetBackend: 'raknet-native', version: spec.version, followPort: false, delayedInit: true, conLog: () => {} })
client.on('error', e => { console.log('error:', e.message); process.exit(1) })
client.on('kick', p => { console.log('kicked:', plain(p)); process.exit(1) })
client.on('network_stack_latency', p => { if (p.needs_response) client.queue('network_stack_latency', { timestamp: p.timestamp, needs_response: false }) })
const answer = (status, name, ids = []) => client.write('resource_pack_client_response', { response_status: status, response_status_name: name, resourcepackids: ids })

// The library reads each half of a UUID backwards
const uuid = s => s.replace(/-/g, '').match(/.{16}/g).map(h => h.match(/../g).reverse().join('')).join('').replace(/(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-')

const packs = new Map()
client.once('resource_packs_info', p => {
  const ids = p.texture_packs.map(t => `${uuid(t.uuid)}_${t.version}`)
  console.log('     packs offered:', ids.join(', '), '| required:', p.must_accept)
  client.once('resource_pack_stack', () => answer('completed', 'resourcepackstackfinished'))
  client.on('resource_pack_data_info', i => {
    packs.set(i.pack_id, { parts: [], count: i.chunk_count, version: i.pack_id.split('_')[1] })
    client.write('resource_pack_chunk_request', { pack_id: i.pack_id, chunk_index: 0 })
  })
  client.on('resource_pack_chunk_data', c => {
    const pack = packs.get(c.pack_id) || packs.get([...packs.keys()].find(k => k.startsWith(c.pack_id.split('_')[0])))
    pack.parts[c.chunk_index] = c.payload
    if (c.chunk_index + 1 < pack.count) client.write('resource_pack_chunk_request', { pack_id: c.pack_id, chunk_index: c.chunk_index + 1 })
    else pack.data = Buffer.concat(pack.parts)
    if (packs.size === ids.length && [...packs.values()].every(x => x.data)) answer('have_all_packs', 'downloadingfinished')
  })
  answer('send_packs', 'downloading', ids)
  client.queue('client_cache_status', { enabled: false })
})
// The names of the properties of each creature, in the order in which their numbers come
const props = new Map()
client.on('sync_entity_property', p => {
  const n = p.nbt?.value ?? p.nbt
  if (n?.type?.value) props.set(n.type.value, (n.properties?.value?.value ?? []).map(x => x.name?.value))
})
client.once('start_game', () => client.queue('request_chunk_radius', { chunk_radius: 6, max_radius: 6 }))

client.once('connect_allowed', () => client.connect())
client.init()

// The turn of a bone of Bedrock, as in export/turning.py, and how many degrees there are between two of them
function lies (...degrees) {
  const [x, y, z] = degrees.map((d, i) => d * Math.PI / 360 * (i === 1 ? 1 : -1)), [a, b, c] = [x, y, z].map(Math.cos), [d, e, f] = [x, y, z].map(Math.sin)
  return [d * b * c - a * e * f, a * e * c + d * b * f, a * b * f - d * e * c, a * b * c + d * e * f]
}
const apart = (p, q) => 2 * Math.acos(Math.min(1, Math.abs(p.reduce((sum, v, i) => sum + v * q[i], 0)))) * 180 / Math.PI

async function main () {
  const ids = until('available_entity_identifiers', 'entity list')
  const registry = until('item_registry', 'list of items').catch(() => null)
  const world = await until('start_game', 'world')
  show('a Bedrock player gets into the world', true, `protocol ${client.options.version}`)
  show('and its game moves creatures as far away as the server does', world.server_chunk_tick_range === spec.chunks, `${world.server_chunk_tick_range} chunks`)
  const list = plain((await ids).nbt)
  const got = [...packs.values()].map(p => sha(p.data))
  for (const path of spec.packs) show(`${path.split('/').pop()} arrives byte for byte`, got.includes(sha(fs.readFileSync(path))))
  cmd(`gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`, 'kill @e[type=!minecraft:player]')
  await wait(2000)

  let came = []
  client.on('add_entity', p => came.push(p.entity_type)).on('remove_entity', () => came.push('(removal)'))
  for (const e of spec.entities) {
    came = []
    show(`${e.id} is on the list of entities`, list.includes(e.id))
    const arrives = until('add_entity', 'entity', p => p.entity_type === e.id, 8000)
    let early = null                                         // a bar without a condition is there before anything else is looked at
    const barred = p => { if (p.type === 'show_bar') early = p }
    client.on('boss_event', barred)
    cmd(`summon ${e.id} 0.5 ${e.swings ? G + 1 : G} 0.5 {${e.swings ? 'Rotation:[90f,0f]' : 'NoAI:1b'},Tags:["bot"]}`)
    const here = await comes(`${e.id} arrives as itself`, arrives)
    if (!here) {
      console.log(`     what came instead: ${came.join(', ') || 'nothing'}; on the server: ${cmd('execute if entity @e[tag=bot]')}`)
      cmd('mcfa remove @e[tag=bot]')
      continue
    }
    const meta = k => here.metadata.find(m => m.key === k)?.value
    const size = [meta('boundingbox_width'), meta('boundingbox_height')]
    show('  with its hitbox', Math.abs(size[0] - e.width) < 0.01 && Math.abs(size[1] - e.height) < 0.01, size.map(v => (+v).toFixed(2)).join(' x '))
    if (e.clip) {
      const change = until('set_entity_data', 'change of its properties', p => p.runtime_entity_id === here.runtime_id && p.properties?.floats?.length > 0, 6000)
      cmd(`mcfa pose @e[tag=bot] ${e.clip} 0.1`)
      await comes(`  and takes a pose of ${e.clip}`, change)
    }
    if (!e.swings) cmd('execute as @e[tag=bot] at @s run tp @s ~ ~ ~ 90 0')      // that it did not turn by itself is only for Java: Geyser does not know that message
    if (e.hurt) {
      const cry = until('play_sound', 'sound', p => p.name === e.hurt, 6000)
      cmd('damage @e[tag=bot,limit=1] 1 minecraft:generic')
      await comes(`  and cries ${e.hurt}`, cry)
    }
    if (e.thing) {
      let red = 0
      const seen = p => { if (p.runtime_entity_id === here.runtime_id && /hurt/.test(String(p.event_id))) red++ }
      client.on('entity_event', seen)
      cmd('damage @e[tag=bot,limit=1] 1 minecraft:player_attack')
      await wait(600)
      client.removeListener('entity_event', seen)
      show('  and does not turn red', red === 0, red)
    }
    if (e.swings) {
      // It hangs in one place and only turns, also a quarter to the side, where three angles say little
      const places = [], angles = {}, ways = []
      const move = p => { if ((p.runtime_entity_id ?? p.runtime_id) === here.runtime_id && p.position) places.push(p.position) }
      const turn = p => {
        if (p.runtime_entity_id !== here.runtime_id) return
        for (const { index, value } of p.properties?.floats || []) angles[index] = value
        ways.push(lies(...Object.keys(angles).sort((a, b) => a - b).slice(-3).map(k => angles[k])))
      }
      client.on('move_entity', move).on('set_entity_data', turn)
      cmd('execute as @e[tag=bot] at @s run mcfa push @s 4 0 0')
      await wait(1500)
      client.off('move_entity', move).off('set_entity_data', turn)
      const strays = Math.max(0, ...places.map(p => Math.hypot(p.x - here.position.x, p.y - here.position.y, p.z - here.position.z)))
      show('  and stays on its hook when it swings', strays < 0.01, strays.toFixed(3))
      const steps = ways.slice(1).map((w, i) => apart(w, ways[i])), far = Math.max(0, ...ways.map(w => apart(w, ways[0])))
      show('  and turns with it, without a jump', far > 3 && Math.max(...steps) < 30, `${far.toFixed(1)} degrees, at most ${Math.max(0, ...steps).toFixed(1)} at once`)
    }
    client.removeListener('boss_event', barred)
    if (e.bar) {
      const bar = early ? Promise.resolve(early) : until('boss_event', 'bar', p => p.type === 'show_bar', 6000)
      for (const c of e.when || []) cmd(c)
      const p = await comes('  and has a bar', bar, p => p.title)
      if (p) show('  with its name', plain(p.title).includes(e.title), p.title)
    }
    if (e.talk || e.shop) {
      cmd(`gamemode creative ${ME}`, `tag ${ME} add bot_player`, `tp ${ME} 0.5 ${G} -4`)
      await wait(300)
    }
    if (e.talk) {
      const has = text => p => plain(p).replace(/\\+n/g, ' ').includes(text.replace(/\n/g, ' '))
      for (const c of [...e.talk.when, ...(e.talk.ready || [])]) cmd(c)
      const form = until('modal_form_request', 'form', has(e.talk.text), 6000)
      cmd(`execute as ${ME} run mcfa talk @e[tag=bot,limit=1]`)
      const p = await comes('  and its conversation is a form', form)
      let open = p
      if (p) {
        show('  with its choices', e.talk.choices.every(c => p.data.includes(c)), p.data)
        if (e.talk.press) {
          const next = until('modal_form_request', 'next page', has(e.talk.then), 6000)
          const buttons = JSON.parse(p.data).buttons.map(b => b.text || '')
          client.queue('modal_form_response', { form_id: p.form_id, has_response_data: true, data: String(buttons.findIndex(b => b.includes(e.talk.press))), has_cancel_reason: false })
          open = await comes(`  and "${e.talk.press}" goes on`, next)
        }
      }
      // What stays open keeps every later screen and form away, as it does for a real player
      if (open) client.queue('modal_form_response', { form_id: open.form_id, has_response_data: false, has_cancel_reason: true, cancel_reason: 'closed' })
      await wait(300)
    }
    if (e.shop) {
      const trade = until('update_trade', 'shop', () => true, 6000)
      cmd(`execute as ${ME} run mcfa talk @e[tag=bot,limit=1] shop`)
      const p = await comes('  and its shop opens', trade, p => plain(p.offers).slice(0, 200))
      if (p) client.write('container_close', { window_id: p.window_id, window_type: p.window_type, server: false })
      await wait(300)
    }
    if (e.talk || e.shop) cmd(`gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`)
    if (e.dies) {
      // That game lets a creature fall over, and takes it away within a second, when it hears that it died or has no health left. Then nobody sees the clip for it
      let ends = 0
      const died = p => { if (p.runtime_entity_id === here.runtime_id && (p.event_id === 'death_animation' || p.attributes?.some(a => a.name === 'minecraft:health' && a.current <= 0))) ends++ }
      const away = until('remove_entity', 'end', p => p.entity_id_self === here.unique_id, e.dies * 1000 + 8000), began = Date.now()
      client.on('entity_event', died).on('update_attributes', died)
      cmd('kill @e[tag=bot]')
      const lay = await comes('  and dies', away)
      client.off('entity_event', died).off('update_attributes', died)
      show('  in its own time', ends === 0 && Date.now() - began > e.dies * 1000 - 300, `${((Date.now() - began) / 1000).toFixed(1)} s, for a clip of ${e.dies}` + (ends ? '; the game is told that it is dead' : ''))
      if (lay) continue
    }
    const gone = until('remove_entity', 'removal', () => true, 8000)
    cmd('mcfa remove @e[tag=bot]')
    await comes('  and goes away', gone)
  }
  // A bar belongs to a creature there, and that game forgets all creatures on its way to another world: a bar of one that it does not know is an empty place
  const barred = spec.entities.find(e => e.bar && !(e.when || []).length)
  if (barred) {
    const known = new Set(), bars = new Map()
    client.on('add_entity', p => known.add(p.unique_id)).on('remove_entity', p => known.delete(p.entity_id_self))
    client.on('boss_event', p => { if (p.type === 'show_bar') bars.set(p.target_entity_id, p.title); else if (p.type === 'hide_bar') bars.delete(p.target_entity_id) })
    client.on('change_dimension', async () => {
      await wait(3000)                                // as long as a real game takes
      known.clear()
      client.queue('player_action', { runtime_entity_id: world.runtime_entity_id, action: 'dimension_change_ack', position: { x: 0, y: 0, z: 0 }, result_position: { x: 0, y: 0, z: 0 }, face: 0 })
    })
    cmd(`execute in minecraft:the_end run tp ${ME} 0.5 200 0.5`, 'execute in minecraft:the_end run forceload add 0 0')
    await wait(4000)
    cmd(`execute in minecraft:the_end run summon ${barred.id} 0.5 198 0.5 {NoAI:1b,NoGravity:1b,Tags:["bot"]}`, `execute in minecraft:overworld run tp ${ME} 0.5 ${G + 4} -8`)
    await wait(4000)
    bars.clear()
    cmd(`execute in minecraft:the_end run tp ${ME} 0.5 200 0.5`)
    await wait(8000)
    const shown = [...bars].filter(([id]) => known.has(id)).map(([, title]) => title)
    show('a bar of who waits in another world is there', shown.some(t => t.includes(barred.title)), `${plain(shown)} of ${plain([...bars.values()])}`)
    cmd('execute in minecraft:the_end run mcfa remove @e[tag=bot]', 'execute in minecraft:the_end run forceload remove 0 0', `execute in minecraft:overworld run tp ${ME} 0.5 ${G + 4} -8`)
    await wait(4000)
  }
  {                                                  // A cloud on the ground: Geyser can only give it blue curls, so they get its particles and not the cloud
    const clouds = new Set()
    let puffs = 0
    const came = p => { if (/area_effect_cloud/.test(p.entity_type)) clouds.add(p.unique_id) }, went = p => clouds.delete(p.entity_id_self), puff = p => { if (/particle|dragon_breath/.test(p.particle_name || String(p.event)) && Math.hypot(p.position.x - 0.5, p.position.y - G, p.position.z - 0.5) < 5) puffs++ }      // an older Geyser sends them as events, with a number that the library reads as another
    client.on('add_entity', came).on('remove_entity', went).on('spawn_particle_effect', puff).on('level_event', puff)
    cmd(`summon area_effect_cloud 0.5 ${G} 0.5 {Radius:3f,Duration:60,custom_particle:{type:"minecraft:dragon_breath",power:1.0f}}`)
    await wait(1500)
    client.off('add_entity', came).off('remove_entity', went).off('spawn_particle_effect', puff).off('level_event', puff)
    show("a cloud of dragon's breath has its own particles", clouds.size === 0 && puffs > 10, `${puffs} of them` + (clouds.size ? ', and a cloud with curls' : ''))
  }
  // What runs into a Bedrock player: they lose health, and are told to move
  for (const { id, speed, away } of spec.collides) {
    cmd(`gamemode survival ${ME}`, `effect give ${ME} minecraft:instant_health 1 5 true`, `tp ${ME} 0.5 ${G} 0.5`)
    await wait(1500)
    const less = until('update_attributes', 'loss of health', p => p.runtime_entity_id === world.runtime_entity_id && p.attributes.some(a => a.name === 'minecraft:health' && a.current < 20), 6000)
    const moved = until('set_entity_motion', 'push', p => p.runtime_entity_id === world.runtime_entity_id, 6000)
    moved.catch(() => {})
    cmd(`summon ${id} 0.5 ${G + 0.02} ${0.5 - away} {Motion:[0.0,0.0,${Math.min(9.5, speed / 20)}],Tags:["bot"]}`)
    await comes(`${id} hurts a Bedrock player whom it runs into`, less, p => `${p.attributes.find(a => a.name === 'minecraft:health').current} of 20 left`)
    const push = await moved.catch(() => null)
    show('  and pushes them the way that it went', push?.velocity.z > 0.05 && push.velocity.y > 0.05, plain(push?.velocity ?? null))
    cmd('mcfa remove @e[tag=bot]', `gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`)
  }
  const things = [...spec.entities, ...spec.items]
  const items = things.length ? plain((await registry)?.itemstates || []) : ''
  for (const e of things) {
    show(`the item of ${e.id} is known`, items.includes(`"${e.id}_item"`))
    const slot = until('inventory_slot', 'item', p => p.item?.network_id > 0, 6000)
    cmd(`mcfa give ${e.id} ${ME}`)
    const got = await comes('  and arrives', slot, p => `number ${p.item.network_id}`)
    if (got && e.press) {                                // the button is held, and let go again: that wears it down on the server
      if (e.press.take) cmd(`give ${ME} ${e.press.take}`)
      cmd(`gamemode survival ${ME}`, `item replace entity ${ME} weapon.mainhand from entity ${ME} hotbar.${got.slot}`)
      await wait(700)
      const at = { x: 0.5, y: G + 1.62, z: 0.5 }, held = { hotbar_slot: got.slot, held_item: got.item, hand: 'main_hand' }
      const says = (kind, data) => client.write('inventory_transaction', { transaction: { legacy: { legacy_request_id: 0 }, transaction_type: kind, actions: [], transaction_data: { ...held, ...data } } })
      says('item_use', { action_type: 'click_air', trigger_type: 'player_input', block_position: { x: 0, y: 0, z: 0 }, face: 255, player_pos: at, click_pos: { x: 0, y: 0, z: 0 }, block_runtime_id: 0, client_prediction: 'success', client_cooldown_state: 'off' })
      await wait(e.press.seconds * 1000)
      says('item_release', { action_type: 'release', head_pos: at })
      await wait(700)
      show('  and its button can be held', /passed/i.test(cmd(`execute if items entity ${ME} container.* *[damage~{damage:{min:1}}]`)))
      cmd(`gamemode spectator ${ME}`)
    }
    cmd(`clear ${ME}`)
  }
  // Music goes along with the player
  for (const m of spec.music) {
    const starts = until('play_sound', 'music', p => p.name === m.sound, m.wait * 1000), ends = until('stop_sound', 'end', p => p.name === m.sound, 20000)
    ends.catch(() => {})
    cmd(`mcfa music ${m.id} ${ME}`)
    const here = await comes(`the music ${m.id} plays`, starts, p => `loudness ${p.volume}`)
    if (here) show('  and goes along with the player', here.attach_options != null)
    cmd(`mcfa music stop ${ME}`)
    if (here && !m.returns) await comes('  and stops', ends)          // what fits this place or hour begins again by itself
  }
  // A screen is a chest whose pictures are items; a player taps one, and the server does something
  const kinds = spec.menus.length ? new Map(((await registry)?.itemstates || []).map(i => [i.name, i.runtime_id])) : null
  for (const m of spec.menus) {
    cmd(`gamemode survival ${ME}`, `clear ${ME}`, ...(m.button ? [...m.button.give.map(g => g.replace('{}', ME)), `execute as ${ME} run mcfa score ${m.button.number} 0`] : []))
    await wait(500)
    const open = until('container_open', 'screen', () => true, 8000)
    let inside = null
    const fill = p => { if (p.input?.length >= 9 && p.input.length % 9 === 0 && p.window_id !== 'inventory') inside = p.input }
    client.on('inventory_content', fill)
    cmd(`mcfa menu ${m.id} ${ME}`)
    const window = await comes(`the screen ${m.id} opens`, open, p => String(p.window_type))
    await wait(1500)
    client.off('inventory_content', fill)
    if (!window || !inside) { show('  and has something in it', false, 'nothing arrives'); continue }
    const number = i => inside[i]?.network_id
    const wrong = m.there.filter(([i, id]) => number(i) !== kinds.get(`${id}_item`)).map(([i, id]) => `${id}: ${number(i)}`)
    show(`  with ${m.there.length} pictures of its own`, wrong.length === 0, wrong.join('; '))
    if (m.blank) show('  and what is no place has the color of the screen', inside.filter(i => i.network_id === kinds.get(`${m.blank}_item`)).length > 0)
    if (m.button) {
      const from = inside[m.button.slot], place = (kind, slot, id) => ({ slot_type: { container_id: kind }, slot, stack_id: id })
      const says = until('item_stack_response', 'answer', () => true, 6000).catch(() => null)
      client.write('item_stack_request', { requests: [{ request_id: -3, actions: [{ type_id: 'take', legacy_type_id: 0, count: 1, source: place('container', m.button.slot, from.stack_id ?? 0), destination: place('cursor', 0, 0) }], custom_names: [], cause: -1 }] })
      await says
      await wait(700)
      show('  and a tap on a button does something', !/ 0$|is 0\b/.test(cmd(`execute as ${ME} run mcfa score ${m.button.number}`).trim()), cmd(`execute as ${ME} run mcfa score ${m.button.number}`))
      show('  and gives nobody its picture', !/passed/i.test(cmd(`execute if items entity ${ME} container.* *[custom_data~{mcforall_screen:1b}]`)))
    }
    client.write('container_close', { window_id: window.window_id, window_type: window.window_type, server: false })
    await wait(500)
    cmd(`clear ${ME}`)
  }
  if (spec.menus.length) cmd(`gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`)
  // Bedrock knows a block by a number, so it has to be another one than that of air, of stone and of every other look
  const numbers = new Map()
  const number = async (block, name) => {
    await new Promise(r => setTimeout(r, 200))                     // a machine that goes out tells so a moment later
    // Several blocks at once come in one packet: the parts of one that is larger than a block
    const here = c => c.x === 0 && c.y === G && c.z === 2
    const change = Promise.any([until('update_block', 'block', p => here(p.position), 6000), until('update_subchunk_blocks', 'blocks', p => p.blocks.some(b => here(b.position)), 6000)
      .then(p => ({ block_runtime_id: p.blocks.find(b => here(b.position)).runtime_id }))])
    cmd(`setblock 0 ${G} 2 ${block}`)
    const p = await change.catch(() => null)
    const same = p && [...numbers].find(([, n]) => n === p.block_runtime_id)
    if (p) numbers.set(name, p.block_runtime_id)
    return p ? (same ? `it looks like ${same[0]}` : '') : 'nothing arrives'
  }
  if (spec.blocks.length) for (const b of ['minecraft:stone', 'minecraft:air']) await number(b, b)
  for (const b of spec.blocks) {
    const known = plain(world.block_properties || []), missing = b.looks.map(l => l[1]).filter(n => !known.includes(`"${n}"`))
    show(`the block ${b.id} is known`, missing.length === 0, missing.join(', '))
    const wrong = []
    for (let i = 0; i < b.looks.length; i++) {
      const look = () => number(b.looks[i][0] ? `${b.id}[${b.looks[i][0]}]` : b.id, b.looks[i][1])
      let said = await look()
      if (said === 'nothing arrives') {                 // a plant without earth can be gone before anybody is told
        cmd(`setblock 0 ${G} 2 minecraft:air`)
        said = await look()
      }
      if (said) wrong.push(`${b.looks[i][1]}: ${said}`)
    }
    show(`  and arrives as itself${b.looks.length > 1 ? `, in ${b.looks.length} looks` : ''}`, wrong.length === 0, wrong.join('; '))
  }
  if (spec.blocks.length) cmd(`setblock 0 ${G} 2 minecraft:air`)
  // A building comes as many blocks at once. What is not air has to be there, wherever the player looks
  if (spec.rooms.length && !numbers.has('minecraft:air')) for (const b of ['minecraft:stone', 'minecraft:air']) await number(b, b)
  for (const room of spec.rooms) {
    const there = new Map(), put = (p, id) => there.set(`${p.x} ${p.y} ${p.z}`, id)
    const one = p => { if (p.layer === 0) put(p.position, p.block_runtime_id) }, many = p => p.blocks.forEach(b => put(b.position, b.runtime_id))
    client.on('update_block', one).on('update_subchunk_blocks', many)
    cmd(`place template ${room.id} 0 ${G + 1} 2`)
    await wait(2500)
    client.off('update_block', one).off('update_subchunk_blocks', many)
    const solid = [...there.values()].filter(id => id !== numbers.get('minecraft:air')).length
    show(`the building ${room.id} arrives`, solid >= room.blocks, `${solid} of ${room.blocks} blocks, ${new Set(there.values()).size} kinds`)
    cmd(`fill 0 ${G} 2 26 ${G + 27} 28 minecraft:air`, 'kill @e[type=!minecraft:player]')
    await wait(300)
  }
  // A villager of the game shows what the mod lets it sell. Not each of them has it
  if (spec.stalls.length) cmd(`gamemode survival ${ME}`, `clear ${ME}`, `tp ${ME} 0.5 ${G} 0.5`)
  for (const s of spec.stalls) {
    const left = new Set(s.gives)
    const names = new Set()
    for (let i = 0; i < s.tries && left.size; i++) {
      const arrives = until('add_entity', 'villager', p => /villager|wandering_trader/.test(p.entity_type), 6000), shop = until('update_trade', 'shop', () => true, 5000)
      cmd(`summon ${s.kind} 0.5 ${G} 2.5 {Tags:["bot"],NoAI:1b,Silent:1b${s.data}}`)
      const who = await arrives.catch(() => null)
      await wait(400)
      if (who) {
        client.write('inventory_transaction', { transaction: { legacy: { legacy_request_id: 0 }, transaction_type: 'item_use_on_entity', actions: [], transaction_data: {
          entity_runtime_id: who.runtime_id, action_type: 'interact', hotbar_slot: 0, hand: 'main_hand', held_item: { network_id: 0 }, player_pos: { x: 0.5, y: G + 1.62, z: 0.5 }, click_pos: { x: 0, y: 1, z: 0 } } } })
      }
      const p = await shop.catch(() => null)
      if (p) {
        for (const [, n] of plain(p.offers).matchAll(/"Name":\{"type":"string","value":"([^"]*)"/g)) { names.add(n); left.delete(n.replace(/_item$/, '')) }
        client.write('container_close', { window_id: p.window_id, window_type: p.window_type, server: false })
      }
      cmd('tp @e[tag=bot] 0 -200 0', 'kill @e[tag=bot]')
      await wait(300)
    }
    show(`${s.who} sells ${s.gives.join(', ')}`, left.size === 0, left.size ? (names.size ? `it has ${[...names].join(', ')}` : 'no shop opens') : '')
  }
  if (spec.stalls.length) cmd(`gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`)
  for (const id of spec.effects) {
    const space = id.split(':')[0] + ':'
    const particle = until('spawn_particle_effect', 'particles', p => p.particle_name.startsWith(space), 6000)
    cmd(`mcfa effect ${id} 0.5 ${G + 0.5} 0.5`)
    await comes(`effect ${id}`, particle, p => p.particle_name)
  }
  // A piece of a block is a cube of our own pack: with a size, and it turns
  for (const id of spec.rubble) {
    const pieces = new Map(), moved = new Set(), places = new Map()
    let blocks = 0
    const add = p => { if (p.entity_type === 'mcforall:rubble') pieces.set(p.runtime_id, p); else if (/falling_block/.test(p.entity_type)) blocks++ }
    const turn = p => { if (pieces.has(p.runtime_entity_id) && p.properties?.floats?.length > 0) moved.add(p.runtime_entity_id) }
    const move = p => { const id = p.runtime_entity_id ?? p.runtime_id; if (pieces.has(id)) places.set(id, (places.get(id) || 0) + 1) }
    client.on('add_entity', add).on('set_entity_data', turn).on('move_entity', move).on('move_entity_delta', move)
    cmd(`mcfa effect ${id} 0.5 ${G + 0.5} 0.5`)
    for (let i = 0; i < 40 && !moved.size; i++) await wait(100)
    await wait(700)
    client.off('add_entity', add).off('set_entity_data', turn).off('move_entity', move).off('move_entity_delta', move)
    const first = [...pieces.values()][0]
    show(`  ${id} throws pieces`, pieces.size > 0 && blocks === 0, `${pieces.size} cubes, ${blocks} falling blocks`)
    show('  with a block, a size and a turn', first?.properties?.ints?.length === 1 && first?.properties?.floats?.length === 6, plain(first?.properties || null))
    show('  that turn on their way', moved.size > 0, moved.size)
    const most = Math.max(0, ...places.values())             // by itself the game tells the place of a falling block once per second
    show('  and move without jumps', most >= 8, `${most} places in 0.7 seconds`)
  }
  // A picture on the ground is cut to the blocks there: a piece for each top and side. A stain ends at the edge
  const lying = [...spec.marks, ...spec.stains]
  if (lying.length) cmd(`setblock 1 ${G} 0 minecraft:stone`)
  for (const id of lying) {
    const stain = spec.stains.includes(id)
    const seen = {}, on = p => { const [, part] = p.particle_name.match(/_(top|x|z)$/) || []; if (part && p.particle_name.startsWith(id + '_')) seen[part] = (seen[part] || 0) + 1 }
    client.on('spawn_particle_effect', on)
    cmd(`mcfa effect ${id} 0.5 ${G + 0.1} 0.5`)
    for (let i = 0; i < 40 && !(seen.top > 1 && (stain || seen.x && seen.z)); i++) await wait(100)
    client.off('spawn_particle_effect', on)
    if (stain) await wait(200)
    show(`  ${id} lies over a block`, seen.top > 1 && (stain ? !seen.x && !seen.z : seen.x > 0 && seen.z > 0), plain(seen))
  }
  if (lying.length) cmd(`setblock 1 ${G} 0 minecraft:air`)
  // A row of marks, ahead: south, because nobody does it
  for (const { id, far } of spec.ahead) {
    let last = 0
    const on = p => { if (p.particle_name.startsWith(id + '_')) last = Math.max(last, p.position.z - 0.5) }
    client.on('spawn_particle_effect', on)
    cmd(`mcfa effect ${id} 0.5 ${G + 0.1} 0.5`)
    for (let i = 0; i < 40 && last < far - 1; i++) await wait(100)
    client.off('spawn_particle_effect', on)
    show(`  ${id} lies ahead`, last >= far - 1, `up to ${last.toFixed(1)} of ${far} blocks`)
  }
  // Bedrock draws nothing beyond 64 blocks: what is large comes nearer, and as much smaller
  for (const { id, size } of spec.large) {
    const near = scale => seen.scale !== null && Math.abs(seen.scale - scale * size) < 0.005 * size
    const seen = { z: null, scale: null }
    let who = null
    const add = p => { if (p.entity_type === id) who = p.runtime_id }
    const move = p => { if (who !== null && (p.runtime_entity_id ?? p.runtime_id) === who && (p.position?.z ?? p.z) !== undefined) seen.z = p.position?.z ?? p.z }
    const data = p => { const s = p.runtime_entity_id === who && p.metadata.find(m => m.key === 'scale'); if (s) seen.scale = s.value }
    client.on('add_entity', add).on('move_entity', move).on('move_entity_delta', move).on('set_entity_data', data)
    cmd(`tp ${ME} 0.5 ${G} 0.5`)
    await wait(500)
    cmd(`summon ${id} 0.5 ${G} 72.5 {NoAI:1b,Tags:["bot"]}`)
    // New land that far away takes a while, and who stands still there is only told about to a player who has that land already
    for (let i = 0; i < 25 && who === null; i++) { await wait(400); cmd(`tp @e[tag=bot] 0.5 ${G} ${i % 2 ? 73.5 : 72.5}`) }
    cmd(`tp @e[tag=bot] 0.5 ${G} 72.5`)
    for (let i = 0; i < 40 && !(near(0.777) && Math.abs(seen.z - 56.5) < 0.3); i++) await wait(100)
    show(`${id} at 72 blocks comes to 56`, near(0.777) && Math.abs(seen.z - 56.5) < 0.3, plain(seen))
    cmd(`tp @e[tag=bot] 0.5 ${G} 69.5`)               // a short way, that the game tells as a step from where it was
    await wait(800)
    show('  also when it walks', Math.abs(seen.z - 56.5) < 0.3, plain(seen))
    cmd(`tp @e[tag=bot] 0.5 ${G} 30.5`)
    for (let i = 0; i < 60 && !(near(1) && Math.abs(seen.z - 30.5) < 0.1); i++) await wait(100)
    await wait(300)
    show('  and at 30 blocks it is itself again', near(1) && Math.abs(seen.z - 30.5) < 0.1, plain(seen))
    client.off('add_entity', add).off('move_entity', move).off('move_entity_delta', move).off('set_entity_data', data)
    cmd('mcfa remove @e[tag=bot]', `tp ${ME} 0.5 ${G + 4} -8`)
  }
  // Who rides through the air sees the clip for that, and it goes on: one that begins again and again stands still to the eye
  for (const { id, clips, flies } of spec.rides) {
    const base = (props.get(id) || []).findIndex(n => n?.endsWith(':base')), plays = []
    let who = null
    const hear = p => { for (const { index, value } of p.properties?.ints || []) if (index === base) plays.push(clips[value]) }
    const add = p => { if (p.entity_type === id) { who = p.runtime_id; hear(p) } }
    const data = p => { if (who !== null && p.runtime_entity_id === who) hear(p) }
    client.on('add_entity', add).on('set_entity_data', data)
    cmd(`gamemode creative ${ME}`, `tp ${ME} 0.5 ${G + 24} 0.5`, `summon ${id} 0.5 ${G + 24} 0.5 {Tags:["bot"]}`)
    const sits = until('set_entity_link', 'rider', () => true, 6000)
    for (let i = 0; i < 20 && who === null; i++) await wait(100)
    cmd(`ride ${ONE} mount @e[tag=bot,limit=1]`)
    await comes(`a Bedrock player gets on ${id}`, sits)
    for (let i = 0; i < 40 && !flies.includes(plays.at(-1)); i++) await wait(100)
    const before = plays.length
    await wait(1500)
    show('  and sees it fly, without a clip that begins again and again', flies.includes(plays.at(-1)) && plays.length - before < 3, plays.join(', '))
    client.off('add_entity', add).off('set_entity_data', data)
    cmd(`ride ${ONE} dismount`, 'mcfa remove @e[tag=bot]', `gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`)
  }
  for (const { id, clip, length } of spec.holds) {     // it takes them: they hang there, and do not look at its hearts
    cmd(`effect give ${ME} minecraft:resistance 60 4 true`, `gamemode survival ${ME}`, `tp ${ME} 0.5 ${G} -1.5`, `summon ${id} 0.5 ${G} 0.5 {Rotation:[180f,0f],Tags:["bot"]}`, 'mcfa mind @e[tag=bot] false')
    await wait(1000)
    const taken = until('set_entity_link', 'link', p => Number(p.link.rider_entity_id) === Number(world.runtime_entity_id) && p.link.type !== 0, length * 1000 + 4000)
    const hides = until('set_hud', 'hearts', p => p.visibility === 'hide' && /vehicle|20/i.test(plain(p.elements)), length * 1000 + 4000)
    hides.catch(() => {})
    cmd(`execute as ${ME} at @s run mcfa attack @e[tag=bot] ${clip}`)
    const got = await comes(`${id} takes a Bedrock player`, taken)
    if (got) await comes('  and its hearts are not in their view', hides)
    const back = until('set_hud', 'hearts back', p => p.visibility !== 'hide', 22000)
    back.catch(() => {})
    await wait(length * 1000)
    cmd('mcfa remove @e[tag=bot]')
    if (got) await comes('  until it lets go', back)
    cmd(`gamemode spectator ${ME}`, `tp ${ME} 0.5 ${G + 4} -8`)
  }
  // What belongs to the screen: the packet with which it begins, and the one with which it is over
  // The library reads the numbers of set_hud twice as large, so what is not "hide" (0) is "reset"
  const cold = p => p.metadata.find(m => m.key === 'freezing_effect_strength')?.value          // frost is no effect like the others, but a number of the player
  const said = p => plain(p), SCREEN = {
    shake: ['camera_shake', p => p.action === 'add' && p.intensity > 0 && p.intensity <= 0.7],     // at 4 nobody sees what they do any more
    flash: ['spawn_particle_effect', p => p.particle_name.endsWith(':screen_flash')],
    fade: ['camera_instruction', p => p.fade],
    camera: ['camera_instruction', p => p.instruction_set?.position, 'camera_instruction', p => p.clear],
    view: ['camera_instruction', p => p.instruction_set, 'camera_instruction', p => p.clear],
    lock: ['update_client_input_locks', () => true, 'update_client_input_locks', () => true],
    hide: ['set_hud', p => p.visibility === 'hide', 'set_hud', p => p.visibility !== 'hide'],
    haze: ['player_fog', p => p.stack.length > 0, 'player_fog', p => p.stack.length === 0],
    sense: ['mob_effect', p => p.event_id === 'add', 'mob_effect', p => p.event_id === 'remove'],
    frost: ['set_entity_data', p => cold(p) > 0.5, 'set_entity_data', p => cold(p) === 0],
    title: ['set_title', p => /title|bar/.test(p.type)],
    toast: ['toast_request', () => true]
  }
  for (const { id, kinds, lasts } of spec.screens) {
    const begins = kinds.filter(k => SCREEN[k]).map(k => [k, until(SCREEN[k][0], k, SCREEN[k][1], lasts * 1000 + 6000)])
    const ends = []
    for (const [k, begin] of begins) {
      begin.catch(() => {})
      if (SCREEN[k][2]) ends.push([k, begin.then(() => wait(50)).then(() => until(SCREEN[k][2], `end of ${k}`, SCREEN[k][3], lasts * 1000 + 6000))])
    }
    for (const [, end] of ends) end.catch(() => {})
    cmd(`execute as ${ME} at @s run mcfa effect ${id} ~ ~ ~`)
    for (const [k, begin] of begins) await comes(`screen of ${id}: ${k}`, begin, said)
    for (const [k, end] of ends) await comes(`  ${k} is given back`, end)
  }
  const film = spec.screens.find(s => s.kinds.includes('camera') && s.kinds.includes('lock'))
  if (film) {                                        // stopped halfway. A client can lose a clear that comes while its camera moves, so there have to be more
    const begun = until('camera_instruction', 'camera', p => p.instruction_set?.position, film.lasts * 1000 + 6000)
    cmd(`execute as ${ME} at @s run mcfa effect ${film.id} ~ ~ ~`)
    await comes(`${film.id} once more`, begun)
    let clears = 0
    const count = p => { if (p.clear) clears++ }
    client.on('camera_instruction', count)
    const free = until('update_client_input_locks', 'controls', () => true, 3000)
    cmd(`mcfa release ${ME}`)
    await comes('  /mcfa release gives the controls back', free)
    for (let i = 0; i < 20 && clears < 2; i++) await wait(100)
    client.off('camera_instruction', count)
    show('  and the camera, twice', clears >= 2, `${clears} times`)
  }
  if (spec.words.length) cmd(`tag ${ME} add bot_player`, 'tick freeze')      // or the rules of the mod go on with it at once
  for (const { kind, text, before, when } of spec.words) {
    if (before.length) cmd(...before)
    await wait(600)
    const there = kind === 'toast' ? until('toast_request', 'message', p => plain(p).includes(text), 5000) : kind === 'status' ? until('set_title', 'line above the hotbar', p => p.text.replace(/§./g, '').includes(text), 5000) : kind === 'bar' ? until('boss_event', 'bar', p => String(p.title).includes(text), 5000)
      : kind === 'enchantment' ? until('inventory_slot', 'item', p => plain(p.item).includes(text), 5000)
      : until('set_score', 'line', p => p.entries.some(l => String(l.custom_name).includes(text)), 5000)
    there.catch(() => {})
    if (when.length) cmd(...when)
    await comes(`${kind} with "${text}"`, there, p => kind === 'toast' ? `${p.title} / ${p.message}` : kind === 'status' ? `${p.type}: ${p.text}` : kind === 'bar' ? p.title : kind === 'enchantment' ? plain(p.item).slice(0, 200) : p.entries.map(l => l.custom_name).join(' | '))
  }
  if (spec.words.length) cmd('tick unfreeze')
  for (const id of spec.fogs) {
    const inside = until('player_fog', 'fog', p => plain(p.stack).includes(id), 8000)
    cmd(`mcfa fog place bot ${id} -9 ${G - 1} -15 9 ${G + 9} 9`)
    await comes(`fog ${id} comes`, inside)
    const clear = until('player_fog', 'clear air', p => !plain(p.stack).includes(id), 10000)
    cmd('mcfa fog remove bot')
    await comes('  and goes', clear)
  }
}
main().catch(e => { show(e.message, false) }).finally(() => { console.log(failed ? `${failed} failed` : 'all passed'); client.close(); process.exit(failed ? 1 : 0) })
