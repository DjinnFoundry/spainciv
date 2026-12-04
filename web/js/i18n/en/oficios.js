// English strings of the oficios (trades) of «Tres ciudades» (web/js/ext/game/oficios.js, partida.js and
// partidaPanel.js; see web/js/i18n.js). Only Spain's site has them. A sentence carries one rounded figure at most; the
// 10% is the rule's constant (DECISIONS A350).
export default {
  "game.pt.part.oficios": "Trades",
  "game.pt.oficio.tec": "Professionals and technicians",
  "game.pt.oficio.art": "Craft and machine workers",
  "game.pt.oficio.campo": "Farm, forest and fishing",
  "game.pt.oficio.serv": "Services and sales",
  "game.pt.oficio.otros": "Managers, office and elementary jobs",
  "game.pt.oficios.bar": "What those who give an occupation work at",
  "game.pt.oficios.mix.tec": "Here, {x} of the workers are professionals or technicians.",
  "game.pt.oficios.mix.art": "Here, {x} of the workers are craft or machine workers.",
  "game.pt.oficios.mix.campo": "Here, {x} of the workers work on the land or at sea.",
  "game.pt.oficios.mix.serv": "Here, {x} of the workers work in services or sales.",
  "game.pt.oficios.who.tec": "professionals and technicians",
  "game.pt.oficios.who.art": "craft and machine workers",
  "game.pt.oficios.who.campo": "farm, forest and fishing workers",
  "game.pt.oficios.bonus": "More {who} than Spain as a whole: {pct}% more {yield}.",
  "game.pt.oficios.flipLose": "With this hex your city would no longer have more {who} than Spain as a whole and would lose its extra {yield}.",
  "game.pt.oficios.flipGain": "With this hex your city would have more {who} than Spain as a whole and would gain extra {yield}.",
  "game.pt.oficios.logGain": "{name} now has more {who} than Spain as a whole: its {yield} goes up {pct}%.",
  "game.pt.oficios.logLose": "{name} no longer has more {who} than Spain as a whole and loses its extra {yield}.",
  "game.pt.rule.oficios": "Each turn, every city looks at what its residents work at in the 2024 census. If it has more professionals and technicians than Spain as a whole (there they are {tec}% of those who give an occupation), its Science yields {pct}% more; if it has more craft and machine workers ({art}% in Spain), its Production; and if it has more farm, forest and fishing workers ({campo}%), its Food. Being above Spain's figure is enough, and growing towards a town of another trade can take you below it. Services and sales, managers, office and elementary jobs are shown but score nothing. The extra is scored separately, under Trades: it does not change the census figures. This is a rule of the game.",
  "game.pt.exact.oficios": "{share}% of those who give an occupation; in Spain, {spain}%",
  "game.pt.exact.oficiosAbove": "above Spain in: {list}",
  "game.pt.exact.oficiosSource": "Trades: {vintage}, tables 69991 (municipalities of 500 residents or more) and 69959 (provinces)",
};
