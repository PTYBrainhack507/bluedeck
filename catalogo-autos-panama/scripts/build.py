#!/usr/bin/env python3
"""Build catalog HTML from data/*.json. Usage: build.py <catdir>"""
import json, sys, os, re, glob, html, math
from PIL import Image

CAT = sys.argv[1]
DATA = os.path.join(CAT, 'data')
OPT = os.path.join(CAT, 'img_opt')
os.makedirs(OPT, exist_ok=True)
TODAY = '7 de diciembre de 2026'

def e(s):
    return html.escape('' if s is None else str(s))

def money(v):
    return 'US$ {:,.0f}'.format(v) if v is not None else 'N/D'

# ---------------- load ----------------
vehicles, brands_checked, not_found = [], [], []
for f in sorted(glob.glob(os.path.join(DATA, '*.json'))):
    try:
        d = json.load(open(f))
    except Exception as ex:
        print('BAD JSON', f, ex); continue
    for v in d.get('vehicles', []):
        v['_group'] = d.get('group')
        vehicles.append(v)
    brands_checked += d.get('brands_checked', [])
    not_found += d.get('not_found', [])

# ---- editorial corrections (documented) ----
EXCLUDE = {
    ('Ford', 'Escape Hybrid'): 'Precio US$38,900–42,900 (Cincuentenario), pero el propio distribuidor documenta el modelo como 2023/2024; no cumple el criterio de año modelo 2026/2027. Confirmar con la agencia.',
    ('Ford', 'Ranger', 'XL'): 'US$35,900 publicado solo por Distribuidora David (Chiriquí), con motor y año no especificados e inconsistente con el distribuidor principal (Ranger desde US$45,900 XLT). Precio no confiable.',
    ('Ford', 'Maverick', 'XL 2.5L Hybrid AWD'): 'US$36,900 publicado solo por Distribuidora David (Chiriquí); precios de ese sitio no coinciden con los del distribuidor principal. Precio no confiable.',
    ('Chevrolet', 'Trax', 'RS 1.2T 4x2 AT'): 'Valor US$32,941 tomado de metadatos de chevrolet.com.pa (equivale a 28,000 ÷ 0.85, probable artefacto de la calculadora). La página muestra «Solicitud de precio».',
}
kept = []
for v in vehicles:
    k3 = (v['brand'], v['model'], v.get('version'))
    k2 = (v['brand'], v['model'])
    reason = EXCLUDE.get(k3) or EXCLUDE.get(k2)
    if reason:
        nf = {'brand': v['brand'], 'model': f"{v['model']} {v.get('version') or ''}".strip(), 'reason': 'Excluido: ' + reason}
        if nf not in not_found: not_found.append(nf)
        continue
    # itbms label normalisation: 'No' with identical prices means the source did not say
    try:
        if v.get('itbms_included') == 'No' and abs(float(v.get('price_with_itbms_usd') or 0) - float(v.get('price_usd') or 0)) < 1:
            v['itbms_included'] = 'No especificado'
    except Exception:
        pass
    if v.get('model_id') == 'toyota-bz4x':
        v['width_mm'] = None  # value not confirmed against an opened source
    if v.get('model_id') == 'changan-cs75-plus':
        v.setdefault('photos', {})['rear'] = 'img/changan-cs75-plus/side.jpg'
        v['_caps'] = {'rear': 'Vista lateral (galería oficial sin trasera 3/4)'}
        v['photo_note'] = 'Fotos oficiales de la galería de Changan Panamá. La galería oficial no publica vista trasera 3/4; se usa la vista lateral oficial.'
    b = v['brand']
    if b.startswith('Aion'): v['brand'] = 'GAC Motor'
    elif '(' in b: v['brand'] = b.split('(')[0].strip()
    if v['brand'] == 'Deepal': v['brand_country'] = v.get('brand_country') or 'China'
    if v['model'].lower().startswith(v['brand'].lower() + ' '): v['model'] = v['model'][len(v['brand']) + 1:]
    if v['model'].startswith('Innova'): v['model'] = 'Innova Zenix'
    ver = str(v.get('version') or '')
    if ver.lower().startswith(v['model'].lower() + ' '): v['version'] = ver[len(v['model']) + 1:]
    kept.append(v)
vehicles = kept

def source_kind(v):
    u = (v.get('price_source_url') or '').lower()
    if 'deagenciapanama' in u: return 'Deagencia Panamá (prensa especializada; precio referencial)'
    if 'bgeneral' in u: return 'Clasificados Banco General (precio suministrado por la agencia)'
    if 'newsinamerica' in u or 'prensa' in u: return 'Comunicado de prensa del distribuidor'
    return 'Sitio oficial del distribuidor o de la marca en Panamá'

def eff_price(v):
    p = v.get('price_with_itbms_usd') or v.get('price_usd')
    try:
        return float(p)
    except Exception:
        return None

# filter + dedupe
seen = {}
clean = []
rejected = []
for v in vehicles:
    p = eff_price(v)
    if p is None or not v.get('price_source_url'):
        rejected.append((v.get('brand'), v.get('model'), v.get('version'), 'sin precio/fuente')); continue
    if p < 30000 or p > 43000:
        rejected.append((v.get('brand'), v.get('model'), v.get('version'), f'fuera de rango {p}')); continue
    key = (str(v.get('brand')).lower().strip(), str(v.get('model')).lower().strip(),
           re.sub(r'\s+', ' ', str(v.get('version')).lower().strip()), str(v.get('year')))
    if key in seen:
        rejected.append((v.get('brand'), v.get('model'), v.get('version'), 'duplicado')); continue
    seen[key] = 1
    v['_price'] = p
    clean.append(v)

# photos: require all 4
PH = ['front', 'rear', 'dash', 'seats']
def photo_path(v, k):
    p = (v.get('photos') or {}).get(k)
    if not p: return None
    if not os.path.isabs(p): p = os.path.join(CAT, p)
    return p if os.path.exists(p) else None

def optimize(src, maxw=1500):
    rel = os.path.relpath(src, CAT).replace('/', '__')
    dst = os.path.join(OPT, os.path.splitext(rel)[0] + '.jpg')
    if not os.path.exists(dst):
        im = Image.open(src)
        im = im.convert('RGB')
        if im.width > maxw:
            im = im.resize((maxw, int(im.height * maxw / im.width)), Image.LANCZOS)
        im.save(dst, 'JPEG', quality=82, optimize=True, progressive=True)
    return dst

final = []
for v in clean:
    paths = {k: photo_path(v, k) for k in PH}
    bad = [k for k, p in paths.items() if not p]
    ok = True
    for k, p in paths.items():
        if p:
            try:
                im = Image.open(p); im.load()
                if im.width < 400: bad.append(k + '(<400px)')
            except Exception:
                bad.append(k + '(corrupta)')
    if bad:
        rejected.append((v.get('brand'), v.get('model'), v.get('version'), 'fotos faltantes: ' + ','.join(bad)))
        continue
    v['_img'] = {k: 'file://' + optimize(p) for k, p in paths.items()}
    final.append(v)

json.dump(rejected, open(os.path.join(CAT, 'rejected.json'), 'w'), ensure_ascii=False, indent=1)
print('vehicles raw', len(vehicles), 'final', len(final), 'rejected', len(rejected))

main = sorted([v for v in final if v['_price'] <= 40000], key=lambda v: (v['brand'].lower(), v['model'].lower(), v['_price']))
extra = sorted([v for v in final if v['_price'] > 40000], key=lambda v: (v['brand'].lower(), v['model'].lower(), v['_price']))

# ---------------- scoring ----------------
PREMIUM = {'lexus': 10, 'bmw': 10, 'mercedes-benz': 10, 'audi': 10, 'volvo': 9, 'mini': 8, 'genesis': 9,
           'lynk & co': 7, 'zeekr': 8, 'hongqi': 7, 'avatr': 8, 'tank': 6, 'jaecoo': 5, 'exeed': 6,
           'mazda': 6, 'peugeot': 5, 'deepal': 5, 'byd': 5, 'jeep': 5, 'volkswagen': 5, 'land rover': 10}
RELIAB = {'toyota': 10, 'lexus': 10, 'honda': 9, 'mazda': 9, 'subaru': 8, 'suzuki': 8, 'mitsubishi': 7,
          'nissan': 7, 'hyundai': 7, 'kia': 7, 'isuzu': 8, 'ford': 6, 'chevrolet': 6, 'volkswagen': 6,
          'bmw': 6, 'mercedes-benz': 6, 'audi': 6, 'volvo': 6, 'mini': 5, 'jeep': 5, 'ram': 5,
          'byd': 6, 'geely': 5, 'chery': 5, 'mg': 5, 'haval': 5, 'gwm': 5, 'tank': 5}
LUXKW = ['cuero', 'piel', 'ventil', 'panor', 'memoria', 'masaje', 'head-up', 'hud', 'premium', 'harman',
         'bose', 'jbl', 'sony', 'infinity', 'burmester', 'bang', 'ambiental', 'eléctric', 'calefac']

def n(x):
    try: return float(x)
    except Exception: return None

def warranty_years(v):
    w = (v.get('warranty') or '').lower()
    best = 0
    for seg in re.split(r';|\+|, ', w):
        if any(k in seg for k in ['bater', 'extensible', 'eléctrico', 'mantenimiento', 'hasta']): continue
        m = re.findall(r'(\d+)\s*a[ñn]os', seg)
        if m: best = max(best, max(int(x) for x in m))
    return best

def lists(v):
    return [str(x) for x in (v.get('tech') or [])], [str(x) for x in (v.get('adas') or [])]

def lux_score(v):
    t, a = lists(v)
    txt = ' '.join(t + a).lower()
    return PREMIUM.get(v['brand'].lower(), 3) * 3 + sum(1 for k in LUXKW if k in txt) * 2 + v['_price'] / 4000

def tech_score(v):
    t, a = lists(v)
    s = len(t) + len(a) * 1.2
    if 'Eléctrico' in (v.get('powertrain') or '') or 'enchufable' in (v.get('powertrain') or ''): s += 2
    return s

def value_score(v):
    hp = n(v.get('hp')) or 120
    t, a = lists(v)
    return (hp * 0.6 + len(t) * 6 + len(a) * 8 + warranty_years(v) * 10 + RELIAB.get(v['brand'].lower(), 4) * 8) / (v['_price'] / 1000)

def is_suv(v):
    return any(k in (v.get('type') or '').lower() for k in ['suv', 'crossover'])

def is_awd(v):
    return (v.get('drivetrain') or '').upper() in ('AWD', '4X4', '4WD') or 'AWD' in (v.get('drivetrain') or '').upper() or '4X4' in (v.get('drivetrain') or '').upper()

def is_elec(v):
    p = (v.get('powertrain') or '').lower()
    return any(k in p for k in ['híbrido', 'hibrido', 'eléctrico', 'electrico', 'hev', 'phev', 'bev', 'erev'])

def name(v):
    return f"{v['brand']} {v['model']} {v.get('version') or ''} {v.get('year') or ''}".strip()

def top(lst, key, k=10):
    # one entry per model to avoid same model filling a list
    out, models = [], set()
    for v in sorted(lst, key=key, reverse=True):
        mid = (v['brand'], v['model'])
        if mid in models: continue
        models.add(mid); out.append(v)
        if len(out) == k: break
    return out

allv = main + extra
RANKS = [
 ('Los 10 mejores en relación calidad-precio', 'Puntaje = (potencia, equipamiento tecnológico, ADAS, años de garantía y confiabilidad de marca) ÷ precio. Solo segmento US$30,000–40,000.',
  top(main, value_score), lambda v: f"{value_score(v):.1f} pts"),
 ('Los 10 más lujosos', 'Ponderación de posicionamiento de marca, elementos de confort (cuero, ventilación, techo panorámico, audio premium, memoria) y precio.',
  top(allv, lux_score), lambda v: f"{lux_score(v):.0f} pts"),
 ('Los 10 más tecnológicos', 'Número de elementos tecnológicos y ADAS documentados por el fabricante, con bonificación a eléctricos e híbridos enchufables.',
  top(allv, tech_score), lambda v: f"{len(lists(v)[0])} tec. / {len(lists(v)[1])} ADAS"),
 ('Los 10 más potentes', 'Potencia máxima combinada declarada por el fabricante (HP).',
  top([v for v in allv if n(v.get('hp'))], lambda v: n(v.get('hp'))), lambda v: f"{n(v.get('hp')):.0f} HP"),
 ('Los mejores interiores', 'Materiales y confort documentados (tapicería, ventilación, pantallas, audio, ambiente) más posicionamiento de marca.',
  top(allv, lambda v: lux_score(v) + tech_score(v) * 0.8), lambda v: v.get('type') or ''),
 ('Los mejores SUV familiares', 'SUV con 7 plazas o más de 4.6 m de largo; se pondera espacio, ADAS y relación precio-equipamiento.',
  top([v for v in allv if is_suv(v) and ((n(v.get('seats')) or 5) >= 7 or (n(v.get('length_mm')) or 0) >= 4600)],
      lambda v: ((n(v.get('seats')) or 5) - 5) * 6 + (n(v.get('length_mm')) or 4500) / 100 + len(lists(v)[1]) * 1.5 + value_score(v)),
  lambda v: f"{v.get('seats') or 'N/D'} plazas · {int(n(v.get('length_mm')) or 0)} mm"),
 ('Los mejores SUV con tracción AWD o 4x4', 'SUV con AWD o 4x4; se pondera potencia, equipamiento y confiabilidad de marca.',
  top([v for v in allv if is_suv(v) and is_awd(v)], lambda v: (n(v.get('hp')) or 150) / 10 + tech_score(v) + RELIAB.get(v['brand'].lower(), 4) * 2),
  lambda v: f"{v.get('drivetrain')} · {v.get('hp') or 'N/D'} HP"),
 ('Los mejores híbridos y eléctricos', 'HEV, PHEV, EREV y BEV; se pondera tecnología, autonomía/consumo declarado y relación precio-equipamiento.',
  top([v for v in allv if is_elec(v)], lambda v: tech_score(v) + value_score(v) + (n(v.get('ev_range_km')) or 0) / 60),
  lambda v: v.get('powertrain') or ''),
 ('Los mejores en confiabilidad y valor de reventa', 'Criterio editorial basado en el historial de confiabilidad de la marca y la liquidez del mercado de usados en Panamá (alta demanda de Toyota, Lexus, Honda, Mazda). No es una medición estadística propia.',
  top(allv, lambda v: RELIAB.get(v['brand'].lower(), 4) * 10 - v['_price'] / 5000 + (3 if 'toyota' in v['brand'].lower() else 0)),
  lambda v: f"Índice marca {RELIAB.get(v['brand'].lower(), 4)}/10"),
 ('Los mejores en garantía y respaldo posventa en Panamá', 'Garantía declarada para Panamá (años) y presencia de red de concesionario/taller del distribuidor.',
  top([v for v in allv if warranty_years(v) > 0], lambda v: warranty_years(v) * 10 + (8 if 'extensible' in (v.get('warranty') or '') else 0) + RELIAB.get(v['brand'].lower(), 4)),
  lambda v: f"{warranty_years(v)} años (vehículo)" + (' · extensible' if 'extensible' in (v.get('warranty') or '') else '')),
]

# ---------------- html ----------------
CSS = open(os.path.join(os.path.dirname(__file__), 'style.css')).read()
pages = []

def short(s, k):
    s = '' if s is None else str(s)
    return s if len(s) <= k else s[:k - 1].rstrip() + '…'

def val(x, unit=''):
    if x is None or x == '' or str(x).lower() in ('null', 'none'):
        return '<span class="nd">No disponible</span>'
    if isinstance(x, (int, float)):
        x = '{:,.0f}'.format(x)
    return e(x) + (f' {unit}' if unit else '')

def dims(v):
    L, W, H = v.get('length_mm'), v.get('width_mm'), v.get('height_mm')
    if not any([L, W, H]): return '<span class="nd">No disponible</span>'
    f = lambda x: '{:,.0f}'.format(n(x)) if n(x) else '—'
    return f'{f(L)} × {f(W)} × {f(H)} mm'

def consumption(v):
    parts = []
    if v.get('consumption'): parts.append(str(v['consumption']))
    if v.get('ev_range_km'): parts.append(f"Autonomía eléctrica: {v['ev_range_km']} km")
    return e(short(' · '.join(parts), 90)) if parts else '<span class="nd">No disponible</span>'

def vehicle_page(v, section, pno):
    t, a = lists(v)
    t = [short(x, 58) for x in t[:8]]
    a = [short(x, 58) for x in a[:8]]
    itb = v.get('itbms_included') or 'No especificado'
    itbtxt = {'Sí': 'ITBMS incluido', 'No': 'Con ITBMS (7%) · precio publicado ' + money(n(v.get('price_usd'))) + ' + ITBMS'}.get(itb, 'ITBMS: no especificado por la fuente')
    rows = [
        ('Tipo', e(v.get('type'))), ('Motorización', e(v.get('powertrain'))),
        ('Motor', val(short(v.get('engine'), 48))),
        ('Cilindrada', val(v.get('displacement_cc'), 'cc') if v.get('displacement_cc') else ('<span class="nd">No aplica (eléctrico)</span>' if 'BEV' in (v.get('powertrain') or '') else '<span class="nd">No disponible</span>')),
        ('Potencia', val(v.get('hp'), 'HP')), ('Torque', val(v.get('torque_nm'), 'Nm')),
        ('Transmisión', val(short(v.get('transmission'), 44))), ('Tracción', val(v.get('drivetrain'))),
        ('Combustible', val(short(v.get('fuel'), 40))), ('Consumo / autonomía', consumption(v)),
        ('Pasajeros', val(v.get('seats'))), ('Largo × ancho × alto', dims(v)),
        ('Garantía Panamá', val(short(v.get('warranty'), 70))), ('Concesionario', val(short(v.get('dealer'), 60))),
    ]
    rows_html = ''.join(f'<tr><th>{k}</th><td>{x}</td></tr>' for k, x in rows)
    li = lambda L: ''.join(f'<li>{e(x)}</li>' for x in L) if L else '<li class="nd">No disponible en la fuente</li>'
    src = v.get('price_source_url', '')
    caps = {'front': 'Exterior delantero 3/4', 'rear': 'Exterior trasero 3/4', 'dash': 'Tablero y pantallas', 'seats': 'Asientos y acabados'}
    caps.update(v.get('_caps') or {})
    yr = v.get('year') or 'Año no especificado'
    return f'''
<section class="page vpage">
  <header class="vtop"><div class="brandtag">{e(v['brand'])}<span>{e(v.get('brand_country'))}</span></div>
  <div class="sect">{e(section)}</div></header>
  <div class="vbody">
    <div class="gallery">
      <div class="hero" style="background-image:url('{v['_img']['front']}')"><span class="cap">{caps['front']}</span></div>
      <div class="thumbs">
        <div style="background-image:url('{v['_img']['rear']}')"><span class="cap">{e(caps['rear'])}</span></div>
        <div style="background-image:url('{v['_img']['dash']}')"><span class="cap">{caps['dash']}</span></div>
        <div style="background-image:url('{v['_img']['seats']}')"><span class="cap">{caps['seats']}</span></div>
      </div>
    </div>
    <div class="spec">
      <div class="ttl"><div class="model">{e(v['model'])}</div><div class="ver">{e(short(v.get('version'), 60))} · {e(yr)}</div></div>
      <div class="price"><div class="amt">{money(v['_price'])}</div><div class="itb">{e(itbtxt)}</div>
        <div class="pnote">{e(short(v.get('price_note'), 110))}</div><div class="skind">Fuente: {e(source_kind(v))}</div></div>
      <table class="st">{rows_html}</table>
      <div class="lists"><div><h4>Tecnología</h4><ul>{li(t)}</ul></div><div><h4>Asistencias (ADAS)</h4><ul>{li(a)}</ul></div></div>
    </div>
  </div>
  <footer class="vfoot"><div class="src">Fuente del precio: <a href="{e(src)}">{e(short(src, 110))}</a><br>{e(short(v.get('price_source_note'), 170))}</div>
  <div class="pho">{e(short(v.get('photo_note'), 150))}</div><div class="pn">{pno}</div></footer>
</section>'''

# page planning: cover(1), method(2), toc pages, then vehicles
TOC_ROWS = 26
toc_entries = []  # (kind, text...)
def toc_count(nrows):
    return max(1, math.ceil(nrows / TOC_ROWS))

ntoc_rows = len(main) + len(extra) + 6 + len(set(v['brand'] for v in main)) + len(set(v['brand'] for v in extra))
ntoc = toc_count(ntoc_rows)
BR = 24
bc_all = sorted(brands_checked, key=lambda b: str(b.get('brand')).lower())
nbr = max(1, math.ceil(len(bc_all) / BR))
page = 2 + nbr + ntoc  # last pre-vehicle page
start_main = page + 1
pnum = {}
cur = start_main
for v in main: pnum[id(v)] = cur; cur += 1
start_extra = cur  # divider page
cur = start_extra + 1
extra_div = start_extra
for v in extra: pnum[id(v)] = cur; cur += 1
COMP_ROWS = 22
comp_start = cur
ncomp = max(1, math.ceil(len(allv) / COMP_ROWS))
rank_start = comp_start + ncomp
nrank = math.ceil(len(RANKS) / 2)
gap_start = rank_start + nrank
main_div = None

# cover
cover_img = main[0]['_img']['front'] if main else ''
for v in main:
    if v.get('model_id') == 'hyundai-tucson':
        cover_img = v['_img']['front']; break
brands_main = sorted(set(v['brand'] for v in allv))
pages.append(f'''
<section class="page cover" style="background-image:linear-gradient(90deg,rgba(8,12,20,.94) 0%,rgba(8,12,20,.78) 45%,rgba(8,12,20,.15) 100%),url('{cover_img}')">
 <div class="cv">
  <div class="kick">Catálogo automotriz · Edición diciembre 2026</div>
  <h1>Vehículos nuevos<br>de agencia en Panamá</h1>
  <div class="band">US$30,000 – US$40,000</div>
  <div class="sub">+ sección especial US$40,001 – US$43,000 (negociables con descuento)</div>
  <div class="stats"><div><b>{len(main)}</b><span>versiones US$30–40 mil</span></div><div><b>{len(extra)}</b><span>versiones US$40–43 mil</span></div><div><b>{len(brands_main)}</b><span>marcas</span></div></div>
  <div class="meta">Modelos 2026 y 2027 · SUV, crossovers, sedanes, pickups, híbridos, PHEV y eléctricos<br>Precios en dólares de los Estados Unidos · Investigación al {TODAY}</div>
 </div>
</section>''')

# methodology
bc = sorted(brands_checked, key=lambda b: str(b.get('brand')).lower())
bc_rows = ''.join(f"<tr><td>{e(b.get('brand'))}</td><td>{e(short(b.get('distributor'), 40))}</td><td>{e(short(b.get('status'), 30))}</td><td>{e(short(b.get('notes'), 95))}</td></tr>" for b in bc)
pages.append(f'''
<section class="page method">
 <header class="ptop"><h2>Metodología, alcance y advertencias</h2><span>pág. 2</span></header>
 <div class="mcols one">
  <div class="mtext">
   <p><b>Alcance.</b> Vehículos nuevos (0 km) comercializados por el distribuidor oficial de cada marca en Panamá, años modelo 2026 y 2027, con precio de venta entre US$30,000 y US$40,000. Se agrega una sección de versiones entre US$40,001 y US$43,000. Se incluye cada versión dentro del rango aunque la versión de entrada del modelo cueste menos de US$30,000.</p>
   <p><b>Precios.</b> Solo se usaron precios publicados para Panamá: sitios de distribuidores y marcas, publicaciones oficiales de las agencias, avisos de agencia, promociones bancarias y prensa local. No se usaron precios de otros países. Cada versión indica la URL de la fuente y si el precio incluye el ITBMS (7%). Cuando la fuente no lo indica, se señala como «no especificado». La clasificación por rango se hizo con el precio con ITBMS cuando se conocía.</p>
   <p><b>Vigencia.</b> Los precios de agencia cambian con frecuencia y muchas cifras son promocionales y con vigencia limitada. Confirme precio, versión, disponibilidad y condiciones con el concesionario antes de comprar.</p>
   <p><b>Especificaciones.</b> Tomadas de fichas oficiales del fabricante o del distribuidor; cuando un dato no estaba publicado se indica «No disponible». Las versiones para Panamá pueden diferir de la ficha internacional.</p>
   <p><b>Fotografías.</b> Fotografías reales, preferentemente oficiales del fabricante o distribuidor, incrustadas en este archivo. Cuando corresponden a una versión o mercado distinto, se indica al pie de cada página.</p>
   <p><b>Clasificaciones.</b> Las listas comparativas finales usan criterios explícitos descritos en cada tabla. Las de confiabilidad y reventa son criterio editorial basado en reputación de marca y liquidez de mercado; no son mediciones estadísticas propias.</p>
   <p><b>Exclusiones.</b> Marcas o modelos sin precio público verificable para Panamá no se incluyeron como fichas; se listan al final en «Modelos sin precio verificable».</p>
  </div>
  
 </div>
</section>''')

for bi in range(nbr):
    ch = bc_all[bi * BR:(bi + 1) * BR]
    bc_rows = ''.join(f"<tr><td>{e(b.get('brand'))}</td><td>{e(short(b.get('distributor'), 48))}</td><td>{e(short(b.get('status'), 34))}</td><td>{e(short(b.get('notes'), 120))}</td></tr>" for b in ch)
    pages.append(f'''<section class="page"><header class="ptop"><h2>Marcas y distribuidores revisados {f"({bi+1}/{nbr})" if nbr>1 else ""}</h2><span>pág. {3 + bi}</span></header>
    <table class="gt bct2"><thead><tr><th>Marca</th><th>Distribuidor en Panamá</th><th>Estado</th><th>Observaciones</th></tr></thead><tbody>{bc_rows}</tbody></table></section>''')

# TOC
rows = []
rows.append(('h', 'Sección A · US$30,000 – US$40,000', start_main))
last = None
for v in main:
    if v['brand'] != last: rows.append(('b', v['brand'], pnum[id(v)])); last = v['brand']
    rows.append(('v', v, pnum[id(v)]))
rows.append(('h', 'Sección B · US$40,001 – US$43,000', extra_div))
last = None
for v in extra:
    if v['brand'] != last: rows.append(('b', v['brand'], pnum[id(v)])); last = v['brand']
    rows.append(('v', v, pnum[id(v)]))
rows.append(('h', 'Tabla comparativa general', comp_start))
rows.append(('h', 'Clasificaciones', rank_start))
rows.append(('h', 'Modelos sin precio verificable', gap_start))
chunks = [rows[i:i + TOC_ROWS] for i in range(0, len(rows), TOC_ROWS)]
while len(chunks) < ntoc: chunks.append([])
assert len(chunks) == ntoc, (len(chunks), ntoc)
for ci, ch in enumerate(chunks):
    trs = ''
    for kind, x, p in ch:
        if kind == 'h': trs += f'<tr class="th"><td colspan="3">{e(x)}</td><td>{p}</td></tr>'
        elif kind == 'b': trs += f'<tr class="tb"><td colspan="3">{e(x)}</td><td></td></tr>'
        else: trs += f"<tr><td>{e(x['model'])}</td><td>{e(short(x.get('version'), 55))} · {e(x.get('year'))}</td><td class='r'>{money(x['_price'])}</td><td>{p}</td></tr>"
    pages.append(f'''<section class="page toc"><header class="ptop"><h2>Índice de contenidos</h2><span>pág. {3 + nbr + ci}</span></header>
    <table class="toct">{trs}</table></section>''')

for v in main:
    pages.append(vehicle_page(v, 'Sección A · US$30,000 – 40,000', pnum[id(v)]))
pages.append(f'''<section class="page divider"><div><div class="kick">Sección B</div><h1>US$40,001 – US$43,000</h1>
<p>Versiones que superan el presupuesto base hasta en US$3,000 y que podrían entrar en él mediante descuentos de agencia, bonos de financiamiento o negociación directa. Los descuentos no están garantizados.</p>
<div class="stats"><div><b>{len(extra)}</b><span>versiones</span></div><div><b>{len(set(v['brand'] for v in extra))}</b><span>marcas</span></div></div></div><div class="pn">{extra_div}</div></section>''')
for v in extra:
    pages.append(vehicle_page(v, 'Sección B · US$40,001 – 43,000', pnum[id(v)]))

# comparison
for ci in range(ncomp):
    ch = allv[ci * COMP_ROWS:(ci + 1) * COMP_ROWS]
    trs = ''.join(
        f"<tr><td>{e(v['brand'])}</td><td>{e(short(v['model'] + ' ' + str(v.get('version') or ''), 46))}</td><td>{e(v.get('year'))}</td><td>{e(short(v.get('type'), 18))}</td>"
        f"<td>{e(short(v.get('powertrain'), 24))}</td><td class='r'>{val(v.get('hp'))}</td><td class='r'>{val(v.get('torque_nm'))}</td><td>{e(v.get('drivetrain') or 'N/D')}</td>"
        f"<td class='r'>{e(v.get('seats') or 'N/D')}</td><td>{e(short(v.get('warranty'), 26) or 'N/D')}</td><td class='r b'>{money(v['_price'])}</td><td class='r'>{pnum[id(v)]}</td></tr>"
        for v in ch)
    pages.append(f'''<section class="page comp"><header class="ptop"><h2>Tabla comparativa general {f"({ci+1}/{ncomp})" if ncomp>1 else ""}</h2><span>pág. {comp_start + ci}</span></header>
    <table class="ct"><thead><tr><th>Marca</th><th>Modelo / versión</th><th>Año</th><th>Tipo</th><th>Motorización</th><th>HP</th><th>Nm</th><th>Tracción</th><th>Plazas</th><th>Garantía</th><th>Precio</th><th>Pág.</th></tr></thead><tbody>{trs}</tbody></table></section>''')

# rankings
for ri in range(nrank):
    blocks = ''
    for title, crit, lst, metric in RANKS[ri * 2:ri * 2 + 2]:
        items = ''.join(f"<tr><td class='rk'>{i+1}</td><td><b>{e(v['brand'])} {e(v['model'])}</b> <span class='vv'>{e(short(v.get('version'), 34))}</span></td><td class='r'>{money(v['_price'])}</td><td class='m'>{e(short(metric(v), 34))}</td><td class='r'>{pnum[id(v)]}</td></tr>" for i, v in enumerate(lst))
        if not lst: items = '<tr><td colspan="5" class="nd">Sin vehículos que cumplan el criterio.</td></tr>'
        blocks += f"<div class='rblock'><h3>{e(title)}</h3><p class='crit'>{e(crit)}</p><table class='rt'>{items}</table></div>"
    pages.append(f'''<section class="page ranks"><header class="ptop"><h2>Clasificaciones</h2><span>pág. {rank_start + ri}</span></header><div class="rcols">{blocks}</div></section>''')

# gaps pages
nf = sorted(not_found, key=lambda x: (str(x.get('brand')).lower(), str(x.get('model')).lower()))
GR = 30
for gi in range(0, max(1, len(nf)), GR):
    ch = nf[gi:gi + GR]
    nf_rows = ''.join(f"<tr><td>{e(x.get('brand'))}</td><td>{e(short(x.get('model'), 44))}</td><td>{e(short(x.get('reason'), 150))}</td></tr>" for x in ch)
    intro = '<p class="crit">Modelos que podrían estar en el rango pero cuyo precio en Panamá no pudo verificarse en una fuente pública, que quedaron fuera del rango, o que no se comercializan actualmente. Recomendación: solicitar cotización formal al distribuidor.</p>' if gi == 0 else ''
    pages.append(f'''<section class="page gaps"><header class="ptop"><h2>Modelos sin precio verificable, excluidos o fuera de rango</h2><span>pág. {gap_start + gi // GR}</span></header>{intro}<table class="gt">{nf_rows}</table></section>''')

doc = f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Catálogo vehículos nuevos Panamá US$30-43 mil</title><style>{CSS}</style></head><body>{"".join(pages)}</body></html>'
open(os.path.join(CAT, 'catalogo.html'), 'w').write(doc)
print('pages', len(pages), 'expected last', gap_start, 'main', len(main), 'extra', len(extra))
json.dump({'pages': len(pages), 'expected': gap_start}, open(os.path.join(CAT, 'pages.json'), 'w'))
