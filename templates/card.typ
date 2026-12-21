#let model = json(bytes(sys.inputs.at("card")))

#let ink = rgb("#17231B")
#let muted = rgb("#47584D")
#let primary = rgb("#306442")
#let warn = rgb("#B4690E")
#let danger = rgb("#B42318")
#let line-color = rgb("#D8E1D8")
#let surface = rgb("#FCFDF9")
#let surface-low = rgb("#EFF3ED")
#let primary-container = rgb("#DFEEE1")
#let warn-container = rgb("#FDF0DC")
#let danger-container = rgb("#FBE4E2")
#let mono = ("Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono")

#set page(width: 156mm, height: auto, margin: 5mm, fill: rgb("#E9EEE8"))
#set text(
  font: ("Segoe UI", "Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "DejaVu Sans"),
  size: 10.5pt, lang: "zh", fill: ink,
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
  location: "<path d='M19 10c0 5.1-7 10-7 10s-7-4.9-7-10a7 7 0 0 1 14 0Z'/><circle cx='12' cy='10' r='2.2'/>",
)

#let glyph(name, size: 12.5pt, color: "#306442") = image(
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

#let sheet(body) = block(width: 100%, inset: 14pt, radius: 15pt, fill: surface, body)
#let title(value) = text(size: 19pt, weight: "bold", value)
#let caption(value) = text(size: 9.5pt, fill: muted, value)
#let figure(value, size: 17pt, color: ink) = text(font: mono, weight: "bold", size: size, fill: color, str(value))

#let pill(label, fg: primary, bg: primary-container) = box(
  inset: (x: 6pt, y: 2.5pt), radius: 5pt, fill: bg,
  text(size: 8.5pt, weight: "semibold", fill: fg, label),
)

#let tps-color(raw) = if raw == none { ink } else if raw >= 19.0 { primary } else if raw >= 17.0 { warn } else { danger }

#let identity(name, subtitle, asset, fallback, radius: 50%, badges: ()) = grid(
  columns: (40pt, 1fr), gutter: 10pt, align: horizon,
  picture(asset, fallback, 40pt, radius: radius),
  stack(
    spacing: 4pt,
    grid(
      columns: (auto,) + badges.map(_ => auto), gutter: 6pt, align: horizon,
      title(name),
      ..badges,
    ),
    caption(subtitle),
  ),
)

#let info-label(icon, label) = grid(
  columns: (12.5pt, auto), gutter: 5pt, align: horizon,
  glyph(icon), caption(label),
)

#let metric(icon, name, value, unit) = stack(
  spacing: 5pt,
  info-label(icon, name),
  if icon == "time" {
    text(size: 14pt, weight: "semibold", value)
  } else {
    [#figure(value)#if unit != "" { [#h(3pt)#caption(unit)] }]
  },
)

#let mini-stat(label, value, color: ink, numeric: true, sub: none) = block(
  width: 100%, inset: (x: 7pt, y: 5.5pt), radius: 6pt, fill: surface,
  stack(
    spacing: 2.5pt,
    text(size: 8.5pt, fill: muted, label),
    if numeric {
      [#text(font: mono, size: 10.5pt, weight: "bold", fill: color, str(value))#if sub != none { [#h(3pt)#text(size: 8pt, fill: muted, sub)] }]
    } else {
      text(size: 9.5pt, weight: "semibold", fill: color, str(value))
    },
  ),
)

#let server-subcard(node) = block(
  width: 100%, inset: 9pt, radius: 10pt, fill: surface-low,
  stack(
    spacing: 7pt,
    grid(
      columns: (28pt, 1fr, auto), gutter: 8pt, align: (horizon, horizon, right + horizon),
      picture(node.icon, "server", 28pt, radius: 6pt),
      stack(
        spacing: 2pt,
        text(size: 11.5pt, weight: "bold", node.name),
        caption(if node.at("latency_ms", default: none) != none {
          node.version + " · 延迟 " + str(node.latency_ms) + " ms"
        } else if node.version != "" { node.version } else { node.server_id }),
      ),
      pill(
        if node.capacity != none { str(node.online) + " / " + str(node.capacity) + " 人" } else { str(node.online) + " 人" },
      ),
    ),
    {
      let stats = ()
      if node.tps != none { stats.push(mini-stat("TPS", node.tps, color: tps-color(node.tps_raw))) }
      if node.mspt != none { stats.push(mini-stat("MSPT", node.mspt, sub: "ms")) }
      if node.memory != none { stats.push(mini-stat("内存", node.memory)) }
      if node.uptime != none { stats.push(mini-stat("已运行", node.uptime, numeric: false)) }
      if stats.len() > 0 {
        let widths = if stats.len() == 4 { (1fr, 1fr, 1fr, 1.4fr) } else { (1fr,) * stats.len() }
        grid(columns: widths, gutter: 6pt, ..stats)
      }
    },
  ),
)

#let status-card(m) = sheet[
  #identity(
    m.title,
    if m.availability == "" { m.version } else { m.version + " · " + m.availability },
    m.icon, "server", radius: 9pt,
  )
  #v(12pt)
  #block(width: 100%, inset: 10pt, radius: 10pt, fill: primary-container)[
    #grid(
      columns: (1fr, auto), align: horizon,
      text(size: 10.5pt, weight: "semibold", fill: primary, if m.proxy_count { "代理在线" } else { "在线玩家" }),
      [#figure(m.online, size: 20pt)#if not m.proxy_count and m.capacity != none { box([#h(4pt)#caption("/ " + str(m.capacity))]) }],
    )
    #if not m.proxy_count and m.capacity != none and m.capacity > 0 {
      let occupancy = calc.clamp(m.online / m.capacity, 0, 1)
      v(5pt)
      block(width: 100%, height: 4pt, radius: 3pt, clip: true, fill: rgb("#BED3C2"))[
        #if occupancy > 0 {
          block(width: occupancy * 100%, height: 100%, radius: 3pt, fill: primary)
        }
      ]
    }
  ]
  #if m.metrics.len() > 0 {
    v(11pt)
    grid(
      columns: (1fr, 1fr), column-gutter: 12pt, row-gutter: 10pt,
      ..m.metrics.map(row => metric(..row)),
    )
  }
  #if m.motd != "" or "reported_players" in m {
    v(9pt)
    let details = (
      if m.motd != "" { (caption(m.motd),) } else { () }
    ) + (
      if "reported_players" in m { (caption("子服报告 " + m.reported_players),) } else { () }
    )
    stack(spacing: 5pt, ..details)
  }
  #if m.servers.len() > 0 {
    v(12pt)
    caption("已连接服务器（" + str(m.servers.len()) + "）")
    v(6pt)
    stack(spacing: 7pt, ..m.servers.map(server-subcard))
  }
  #if m.at("offline_servers", default: ()).len() > 0 {
    v(8pt)
    caption("未连接服务器：" + m.offline_servers.join("、"))
  }
]

#let player-name(name) = text(weight: "semibold", size: 10.5pt, name)

#let roster-item(player, show-server: true) = block(width: 100%, inset: 6pt, radius: 8pt, fill: surface-low)[
  #grid(
    columns: (24pt, 1fr, auto), gutter: 7pt, align: (horizon, horizon, right + horizon),
    picture(player.avatar, "person", 24pt),
    if not show-server or player.server == "" { player-name(player.name) } else {
      stack(spacing: 2pt, player-name(player.name), caption(player.server))
    },
    caption(if player.ping == none { "—" } else { player.ping }),
  )
]

#let roster-grid(players, show-server: true) = layout(size => {
  let text-width = (size.width - 7pt) / 2 - 50pt
  let wide = players.any(player =>
    measure(player-name(player.name)).width + measure(caption(if player.ping == none { "—" } else { player.ping })).width > text-width)
  grid(columns: if wide { (1fr,) } else { (1fr, 1fr) }, gutter: 7pt, ..players.map(p => roster-item(p, show-server: show-server)))
})

#let roster-section(m) = [
  #let groups = m.at("groups", default: ())
  #let notice = m.at("notice", default: "")
  #if m.players.len() == 0 and groups.len() == 0 {
    block(width: 100%, inset: 11pt, radius: 8pt, fill: surface-low, caption(if notice != "" { notice } else { "当前没有在线玩家" }))
  } else if groups.len() > 0 {
    stack(
      spacing: 10pt,
      ..groups.map(group => stack(
        spacing: 5pt,
        grid(
          columns: (1fr, auto), align: horizon,
          text(size: 10pt, weight: "bold", fill: primary, group.server),
          pill(str(group.players.len()) + " 人"),
        ),
        roster-grid(group.players, show-server: false),
      )),
    )
  } else {
    roster-grid(m.players, show-server: true)
  }
  #if m.remaining > 0 and m.players.len() > 0 {
    v(8pt)
    align(center, caption(if notice != "" { notice } else { "另有 " + str(m.remaining) + " 名在线玩家" }))
  }
]

#let roster-card(m) = sheet[
  #grid(
    columns: (1fr, auto), column-gutter: 8pt, align: horizon,
    stack(spacing: 4pt, title("在线玩家"), caption(m.title)),
    block(inset: (x: 9pt, y: 5pt), radius: 8pt, fill: primary-container)[
      #text(fill: primary, weight: "semibold", str(m.online) + " 人")
    ],
  )
  #v(11pt)
  #if "sections" in m {
    stack(
      spacing: 12pt,
      ..m.sections.map(section => stack(
        spacing: 7pt,
        grid(
          columns: (1fr, auto), column-gutter: 8pt, align: horizon,
          text(size: 11.5pt, weight: "bold", section.title),
          pill(str(section.online) + " 人"),
        ),
        roster-section(section),
      )),
    )
    if m.offline_servers.len() > 0 {
      v(10pt)
      caption("查询失败：" + m.offline_servers.join("、"))
    }
  } else {
    roster-section(m)
  }
]

#let game-modes = (SURVIVAL: "生存", CREATIVE: "创造", ADVENTURE: "冒险", SPECTATOR: "旁观")

#let bar(ratio, fill-color, track-color: rgb("#D8E1D8")) = block(
  width: 100%, height: 4pt, radius: 3pt, clip: true, fill: track-color,
  if ratio > 0 {
    block(width: calc.clamp(ratio, 0, 1) * 100%, height: 100%, radius: 3pt, fill: fill-color)
  },
)

#let player-card(m) = sheet[
  #let badges = ()
  #if m.at("offline", default: false) {
    badges.push(pill("离线", fg: muted, bg: surface-low))
  } else {
    badges.push(pill("在线", fg: primary, bg: primary-container))
  }
  #if m.at("is_op", default: false) {
    badges.push(pill("OP", fg: warn, bg: warn-container))
  }
  #let subtitle = m.server + if m.at("uuid", default: none) != none { " · " + m.uuid } else { "" }
  #identity(m.title, subtitle, m.avatar, "person", badges: badges)

  #let vitals = ()
  #if m.health != none {
    let max-hp = if m.at("max_health", default: none) != none { m.max_health } else { 20.0 }
    let hp-raw = m.at("health_raw", default: none)
    let hp-ratio = if hp-raw != none and max-hp > 0 { hp-raw / max-hp } else { 0 }
    vitals.push(stack(
      spacing: 4pt,
      info-label("health", "生命值"),
      [#figure(m.health, size: 15pt)#h(3pt)#caption("/ " + str(calc.round(max-hp, digits: 1)))],
      bar(hp-ratio, danger, track-color: danger-container),
    ))
  }
  #if m.at("food_level", default: none) != none {
    let food-ratio = m.food_level / 20.0
    vitals.push(stack(
      spacing: 4pt,
      info-label("food", "饥饿值"),
      [#figure(m.food_level, size: 15pt)#h(3pt)#caption("/ 20")],
      bar(food-ratio, warn, track-color: warn-container),
    ))
  }
  #if m.at("level", default: none) != none {
    let exp-pct = m.at("exp_percent", default: none)
    vitals.push(stack(
      spacing: 4pt,
      info-label("star", "经验等级"),
      [#figure("Lv." + str(m.level), size: 15pt)#if exp-pct != none { [#h(4pt)#caption(str(exp-pct) + "%")] }],
      if exp-pct != none { bar(exp-pct / 100.0, primary, track-color: primary-container) },
    ))
  }
  #if m.ping != none {
    vitals.push(stack(
      spacing: 4pt,
      info-label("latency", "延迟"),
      [#figure(m.ping, size: 15pt)#h(3pt)#caption("ms")],
    ))
  }
  #if vitals.len() > 0 {
    v(12pt)
    block(
      width: 100%, inset: 10pt, radius: 10pt, fill: surface-low,
      grid(
        columns: if vitals.len() == 1 { (1fr,) } else { (1fr, 1fr) },
        column-gutter: 12pt, row-gutter: 10pt,
        ..vitals,
      ),
    )
  }

  #let details = ()
  #if m.world != none { details.push(("所在世界", m.world)) }
  #if m.at("biome", default: none) != none { details.push(("生物群系", m.biome)) }
  #if m.mode != none { details.push(("游戏模式", game-modes.at(m.mode, default: m.mode))) }
  #if m.at("play_time", default: none) != none { details.push(("累计游玩", m.play_time)) }
  #if m.at("first_played", default: none) != none { details.push(("首次加入", m.first_played)) }
  #if m.at("last_seen", default: none) != none { details.push(("最后在线", m.last_seen)) }
  #if details.len() > 0 {
    v(11pt)
    grid(
      columns: (1fr, 1fr), column-gutter: 10pt, row-gutter: 8pt,
      ..details.map(((k, v)) => stack(spacing: 3pt, caption(k), text(weight: "semibold", size: 10pt, str(v)))),
    )
  }

  #if m.coordinates.len() == 3 {
    v(10pt)
    block(width: 100%, inset: 9pt, radius: 9pt, stroke: 0.7pt + line-color)[
      #info-label("location", "坐标")
      #v(5pt)
      #grid(
        columns: (1fr, 1fr, 1fr), gutter: 5pt,
        ..("X", "Y", "Z").zip(m.coordinates).map(((axis, coordinate)) => [
          #caption(axis)#h(5pt)#figure(coordinate, size: 12pt)
        ]),
      )
    ]
  }
]

#(status: status-card, roster: roster-card, player: player-card).at(model.layout)(model)
