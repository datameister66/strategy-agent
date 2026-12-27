// Rebuild assets/vendor/milsymbols.json: npm install milsymbol@3.0.7, then run node build_symbols.js from tools/.
const ms = require('milsymbol');
const AFFIL = {friendly:'F', hostile:'H', neutral:'N', unknown:'U'};
const FUNC = {"infantry":"UCI---","armor":"UCA---","cavalry":"UCR---","artillery":"UCF---","engineer":"UCE---",
  "headquarters":"UH----","mechanized infantry":"UCIZ--","airborne":"UCIA--","supply":"USS---","signal":"UUS---","unit":"U-----"};
const ECH = {"":"-","team":"A","squad":"B","section":"C","platoon":"D","company":"E","battalion":"F","regiment":"G",
  "brigade":"H","division":"I","corps":"J","army":"K","army group":"L"};
const out = {};
for (const st of ["P","A"]) for (const a of Object.values(AFFIL)) for (const f of Object.values(FUNC)) for (const e of Object.values(ECH)) {
  const sidc = `S${a}G${st}${f}-${e}---`;
  if (out[sidc]) continue;
  const s = new ms.Symbol(sidc, {size: 26});
  if (!s.isValid()) { console.error('invalid', sidc); continue; }
  const sz = s.getSize(), an = s.getAnchor();
  out[sidc] = {svg: s.asSVG(), w: +sz.width.toFixed(1), h: +sz.height.toFixed(1), x: +an.x.toFixed(1), y: +an.y.toFixed(1)};
}
require('fs').writeFileSync('../assets/vendor/milsymbols.json', JSON.stringify(out));
console.log(Object.keys(out).length, 'symbols');
