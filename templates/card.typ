#let model = json(bytes(sys.inputs.at("card")))

#let ink = rgb("#172F2A")
#let muted = rgb("#526C66")
#let primary = rgb("#176D54")
#let warn = rgb("#A35F12")
#let danger = rgb("#CD5353")
#let line-color = rgb("#DCE7E3")
#let surface-low = rgb("#F1F6F4")
#let primary-container = rgb("#D9F1E6")
#let warn-container = rgb("#FDF0DC")
#let danger-container = rgb("#FBE4E2")
#let mono = ("Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono")

#set page(width: 156mm, height: auto, margin: 3mm, fill: rgb("#E5EEEA"))
#set text(
  font: ("Segoe UI", "Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "DejaVu Sans"),
  size: 10.5pt, top-edge: 0.85em, bottom-edge: -0.15em, lang: "zh", fill: ink,
)
#set par(leading: 0.4em)
#set block(above: 0pt, below: 0pt)

#let glyph-path = (
  server: "<rect x='4' y='4' width='16' height='7' rx='1.5'/><rect x='4' y='13' width='16' height='7' rx='1.5'/><path d='M8 7.5h.01M8 16.5h.01'/>",
  person: "<circle cx='12' cy='8' r='3.2'/><path d='M5 20v-1.4a7 7 0 0 1 14 0V20'/>",
  pulse: "<path d='M3 12h4l3-7 4 14 3-7h4'/>",
  speed: "<path d='M4.2 17a9 9 0 1 1 15.6 0M12 13l4.4-4.4'/><circle cx='12' cy='13' r='1'/>",
  memory: "<rect x='6' y='6' width='12' height='12' rx='2'/><path d='M9 9h6v6H9zM9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3'/>",
  time: "<circle cx='12' cy='12' r='8.5'/><path d='M12 7v5l3.5 2'/>",
  health: "<path d='M20.2 5.8a4.6 4.6 0 0 0-6.5 0L12 7.5l-1.7-1.7a4.6 4.6 0 0 0-6.5 6.5L12 20l8.2-7.7a4.6 4.6 0 0 0 0-6.5Z'/>",
  food: "<path d='M12 3c4 0 7 2.8 7 6.5 0 2.6-1.5 4.8-3.5 6.2L14 21h-4l-1.5-5.3C6.5 14.3 5 12.1 5 9.5 5 5.8 8 3 12 3Z'/>",
  star: "<path d='m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.8 1-6.1-4.4-4.3 6.1-.9Z'/>",
  latency: "<path d='M4 19h1m4-4v4m5-8v8m5-13v13'/>",
)

#let glyph(name, size: 12.5pt, color: "#176D54") = image(
  bytes(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='"
      + color + "' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'>"
      + glyph-path.at(name) + "</svg>"
  ),
  format: "svg", width: size, height: size,
)

#let picture(png, fallback, size, radius: 50%) = block(
  width: size, height: size, radius: radius, fill: primary-container, clip: true,
  if png == none {
    align(center + horizon, glyph(fallback, size: size * 0.54))
  } else {
    let raw = bytes(range(0, png.len(), step: 2).map(i => int(png.slice(i, i + 2), base: 16)))
    image(raw, format: "png", width: size, height: size)
  },
)

// Shared layout
#let white = rgb("#FFFFFF")
// Give unbroken identifiers (addresses, usernames, biome IDs) safe wrap points.
#let wrap-id(value) = value.replace(regex("[!-~]{12}"), m => m.text + "\u{200b}")
#let caption(value) = text(size: 9.5pt, fill: muted, wrap-id(value))
#let strong-label(value, size: 12pt, color: ink) = text(size: size, weight: "bold", fill: color, wrap-id(value))
#let figure(value, size: 14pt, color: ink) = text(
  font: mono, size: size, weight: "bold", fill: color, str(value),
)
#let rule = line(length: 100%, stroke: 0.6pt + line-color)
#let pill(label, fg: primary, bg: primary-container) = box(
  inset: (x: 6pt, y: 3pt), radius: 5pt, fill: bg,
  strong-label(label, size: 9pt, color: fg),
)
#let bar(ratio, color, track) = block(
  width: 100%, height: 3pt, radius: 2pt, clip: true, fill: track,
  if ratio > 0 {
    block(width: calc.clamp(ratio, 0, 1) * 100%, height: 100%, fill: color)
  },
)
#let info-label(icon, label) = grid(
  columns: (12pt, 1fr), gutter: 4pt, align: horizon,
  glyph(icon, size: 12pt), caption(label),
)
#let alert(label, names) = block(
  width: 100%, fill: warn-container, inset: (x: 9pt, y: 7pt), radius: 6pt,
  grid(
    columns: (auto, 1fr), gutter: 9pt,
    strong-label(label, color: warn, size: 9.5pt), caption(names.join("、")),
  ),
)

// Keep long titles within the column reserved for the server or player.
#let heading(value) = layout(size => {
  let large = strong-label(value, size: 18pt)
  if measure(large).width <= size.width { large }
  else { strong-label(value, size: 14pt) }
})
#let banner(name, subtitle, asset, fallback, right-side, usage: none) = block(
  width: 100%, inset: (x: 15pt, top: 14pt),
)[
  #grid(
    columns: (36pt, 1fr, auto), gutter: 10pt, align: (horizon, horizon, right + horizon),
    picture(asset, fallback, 36pt, radius: 8pt),
    stack(
      spacing: 5pt, heading(name),
      if subtitle != "" { caption(subtitle) },
    ),
    right-side,
  )
  #v(12pt)
  #if usage != none { bar(usage, primary, primary-container) } else { rule }
]
#let counter(online, capacity: none, label: "在线玩家") = stack(
  spacing: 4pt,
  text(size: 9pt, fill: muted, label),
  [#figure(online, size: 19pt, color: primary)#h(3pt)#text(fill: muted, size: 10pt,
    if capacity == none { "人" } else { "/ " + str(capacity) })],
)
#let sheet(header, parts) = block(width: 100%, radius: 13pt, clip: true, fill: white)[
  #header
  #if parts.len() > 0 {
    block(width: 100%, inset: (x: 15pt, y: 13pt), stack(spacing: 12pt, ..parts))
  } else {
    v(13pt, weak: false)
  }
]

// Server status
#let tps-color(raw) = if raw == none { ink } else if raw >= 19 { primary } else if raw >= 17 { warn } else { danger }
#let metric(icon, label, value, unit) = stack(
  spacing: 5pt,
  info-label(icon, label),
  if icon == "time" {
    strong-label(value)
  } else {
    [#figure(value)#if unit != "" { h(3pt); caption(unit) }]
  },
)
#let metrics-panel(metrics) = block(
  width: 100%, fill: surface-low, inset: 11pt, radius: 8pt,
  if metrics.len() == 1 {
    let (icon, label, value, unit) = metrics.first()
    grid(columns: (1fr, auto), align: horizon, info-label(icon, label),
      [#figure(value, size: 12pt) #caption(unit)])
  } else {
    grid(
      columns: (1fr, 1fr), column-gutter: 16pt, row-gutter: 12pt,
      ..metrics.map(row => metric(..row)),
    )
  },
)
#let mini-stat(label, value, color: ink) = stack(
  spacing: 4pt, caption(label), strong-label(value, size: 10.5pt, color: color),
)
#let server-row(node) = {
  let stats = ()
  if node.tps != none { stats.push(mini-stat("TPS", node.tps, color: tps-color(node.tps_raw))) }
  if node.mspt != none { stats.push(mini-stat("MSPT", node.mspt + " ms")) }
  if node.memory != none { stats.push(mini-stat("内存", node.memory)) }
  if node.uptime != none { stats.push(mini-stat("已运行", node.uptime)) }
  let latency = node.at("latency_ms", default: none)
  let count = str(node.online) + if node.capacity != none { " / " + str(node.capacity) } else { "" }
  let version = if node.version != "" { node.version } else { node.server_id }
  grid(
    columns: (28pt, 1fr, auto), gutter: 9pt, align: (horizon, horizon, right + horizon),
    picture(node.icon, "server", 28pt, radius: 6pt),
    stack(spacing: 4pt, strong-label(node.name), if version != node.name { caption(version) }),
    stack(
      spacing: 4pt,
      strong-label(count + " 人", color: primary, size: 11pt),
      if latency != none { caption("延迟 " + str(latency) + " ms") },
    ),
  )
  if stats.len() > 0 {
    v(8pt)
    let widths = if stats.len() == 4 { (0.8fr, 1fr, 1fr, 1.65fr) } else { (1fr,) * stats.len() }
    block(width: 100%, fill: surface-low, radius: 6pt, inset: (x: 9pt, y: 7pt),
      grid(columns: widths, gutter: 6pt, ..stats))
  }
}
#let status-card(m) = {
  let capacity = if not m.proxy_count { m.capacity }
  let usage = if capacity != none and capacity > 0 { m.online / capacity }
  let subtitle = (m.version, m.availability).filter(s => s != "").join(" · ")
  let header = banner(
    m.title, subtitle, m.icon, "server",
    counter(m.online, capacity: capacity, label: if m.proxy_count { "代理在线" } else { "在线玩家" }),
    usage: usage,
  )
  let parts = ()
  if m.metrics.len() > 0 { parts.push(metrics-panel(m.metrics)) }
  if m.motd != "" { parts.push(caption(m.motd)) }
  if "reported_players" in m { parts.push(caption("子服报告  " + m.reported_players)) }
  for node in m.servers {
    if parts.len() > 0 { parts.push(rule) }
    parts.push(server-row(node))
  }
  if m.at("offline_servers", default: ()).len() > 0 {
    parts.push(alert("未连接", m.offline_servers))
  }
  sheet(header, parts)
}

// Online players
#let player-name(value) = strong-label(value, size: 10.5pt)
#let roster-item(player) = block(
  width: 100%, inset: (x: 7pt, y: 5pt), radius: 6pt, fill: surface-low,
  grid(
    columns: (21pt, 1fr, auto), gutter: 6pt, align: (horizon, horizon, right + horizon),
    picture(player.avatar, "person", 21pt, radius: 5pt),
    layout(size => {
      let name = player-name(player.name)
      if measure(name).width > size.width { strong-label(player.name, size: 9.5pt) }
      else { name }
    }),
    if player.ping != none { caption(player.ping) },
  ),
)
#let roster-grid(players) = layout(size => {
  let available = (size.width - 6pt) / 2 - 47pt
  let cells = ()
  let pending = none
  for player in players {
    let ping = if player.ping == none { 0pt } else { measure(caption(player.ping)).width }
    let wide = measure(player-name(player.name)).width + ping > available
    let item = roster-item(player)
    if wide {
      if pending != none { cells.push(grid.cell(colspan: 2, pending)) }
      cells.push(grid.cell(colspan: 2, item))
      pending = none
    } else if pending != none {
      cells.push(pending)
      cells.push(item)
      pending = none
    } else {
      pending = item
    }
  }
  if pending != none { cells.push(grid.cell(colspan: 2, pending)) }
  grid(columns: (1fr, 1fr), gutter: 6pt, ..cells)
})
#let roster-section(m) = {
  let groups = m.at("groups", default: ())
  let notice = m.at("notice", default: "")
  let parts = ()
  for group in groups {
    parts.push(stack(
      spacing: 5pt,
      [#strong-label(group.server, size: 10.5pt, color: primary)#h(6pt)#caption(str(group.players.len()) + " 人")],
      roster-grid(group.players),
    ))
  }
  if groups.len() == 0 and m.players.len() > 0 { parts.push(roster-grid(m.players)) }
  if notice != "" {
    parts.push(caption(notice))
  } else if m.remaining > 0 {
    parts.push(caption("另有 " + str(m.remaining) + " 名在线玩家"))
  } else if m.players.len() == 0 {
    parts.push(caption("当前没有在线玩家"))
  }
  stack(spacing: 9pt, ..parts)
}
#let roster-card(m) = {
  let header = banner("在线玩家", m.title, none, "person", counter(m.online, label: "在线合计"))
  let parts = ()
  if "sections" in m {
    for section in m.sections {
      if parts.len() > 0 { parts.push(rule) }
      parts.push(stack(
        spacing: 9pt,
        grid(
          columns: (1fr, auto), column-gutter: 8pt, align: horizon,
          [#strong-label(section.at("name", default: section.title))#if "address" in section {
            h(6pt); caption(section.address)
          }],
          pill(str(section.online) + " 人"),
        ),
        roster-section(section),
      ))
    }
    if m.offline_servers.len() > 0 {
      parts.push(alert("查询失败", m.offline_servers))
    }
  } else {
    parts.push(roster-section(m))
  }
  sheet(header, parts)
}

// Player details
#let game-modes = (SURVIVAL: "生存", CREATIVE: "创造", ADVENTURE: "冒险", SPECTATOR: "旁观")
#let vital(icon, name, value, unit, ratio, color, track) = stack(
  spacing: 6pt,
  info-label(icon, name),
  [#figure(value, size: 13pt)#if unit != "" { h(3pt); caption(unit) }],
  if ratio != none { bar(ratio, color, track) },
)
#let player-card(m) = {
  let badges = ()
  if m.at("is_op", default: false) { badges.push(pill("OP", fg: warn, bg: warn-container)) }
  if m.at("offline", default: false) {
    badges.push(pill("离线", fg: muted, bg: surface-low))
  } else {
    badges.push(pill("在线"))
  }
  let status = stack(
    spacing: 6pt,
    grid(columns: (auto,) * badges.len(), gutter: 4pt, ..badges),
    if m.ping != none {
      grid(columns: (auto, auto), gutter: 4pt, align: horizon,
        glyph("latency", size: 11pt), caption(m.ping + " ms"))
    },
  )
  let header = banner(m.title, m.server, m.avatar, "person", status)
  let parts = ()
  let vitals = ()
  if m.health != none {
    let max-hp = if m.at("max_health", default: none) != none { m.max_health } else { 20 }
    let hp = m.at("health_raw", default: none)
    let ratio = if hp != none and max-hp > 0 { hp / max-hp }
    vitals.push(vital("health", "生命值", m.health, "/ " + str(calc.round(max-hp, digits: 1)), ratio, danger, danger-container))
  }
  if m.at("food_level", default: none) != none {
    vitals.push(vital("food", "饥饿值", m.food_level, "/ 20", m.food_level / 20, warn, warn-container))
  }
  if m.at("level", default: none) != none {
    let pct = m.at("exp_percent", default: none)
    vitals.push(vital("star", "经验等级", "Lv." + str(m.level),
      if pct != none { str(pct) + "%" } else { "" },
      if pct != none { pct / 100 }, primary, primary-container))
  }
  if vitals.len() > 0 {
    parts.push(grid(columns: (1fr,) * vitals.len(), gutter: 15pt, ..vitals))
  }
  if m.coordinates.len() == 3 {
    parts.push(block(
      width: 100%, inset: 9pt, radius: 6pt, fill: surface-low,
      grid(
        columns: (1fr, 1fr, 1fr), gutter: 6pt,
        ..("X", "Y", "Z").zip(m.coordinates).map(((axis, value)) => [
          #strong-label(axis, color: primary, size: 9pt)#h(5pt)#figure(value, size: 11pt)
        ]),
      ),
    ))
  }
  let mode = if m.mode != none { game-modes.at(m.mode, default: m.mode) }
  let details = (
    ("所在世界", m.world), ("生物群系", m.at("biome", default: none)),
    ("游戏模式", mode), ("累计游玩", m.at("play_time", default: none)),
    ("首次加入（UTC）", m.at("first_played", default: none)), ("最后在线（UTC）", m.at("last_seen", default: none)),
  )
  let fields = ()
  for pair in details.chunks(2) {
    let visible = pair.filter(row => row.last() != none)
    for (key, value) in visible {
      fields.push(grid.cell(colspan: if visible.len() == 1 { 2 } else { 1 },
        stack(spacing: 4pt, caption(key), strong-label(str(value), size: 10.5pt))))
    }
  }
  if fields.len() > 0 {
    parts.push(grid(
      columns: (1fr, 1fr), column-gutter: 15pt, row-gutter: 11pt,
      ..fields,
    ))
  }
  if m.at("uuid", default: none) != none {
    parts.push(stack(spacing: 8pt, rule,
      [#caption("UUID")#h(7pt)#text(font: mono, size: 9pt, fill: muted, m.uuid)]))
  }
  sheet(header, parts)
}

#(status: status-card, roster: roster-card, player: player-card).at(model.layout)(model)
