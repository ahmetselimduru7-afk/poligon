"""
POLİGON - Ursina ile 3D atış oyunu
Kurulum:  pip install ursina
Çalıştır: python poligon.py
"""
import math
import random
from copy import deepcopy
from pathlib import Path

from panda3d.core import loadPrcFileData
from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.shaders import unlit_shader

try:
    from ursina.prefabs.ursfx import ursfx
except ImportError:
    ursfx = None

# FPS ayarları: ekran yenileme kilidi ve kenar yumuşatma kapalı
loadPrcFileData('', 'sync-video 0\nframebuffer-multisample 0\nmultisamples 0')
app = Ursina(title='Poligon', borderless=False, development_mode=False, vsync=False)
window.exit_button.visible = False

SKOR_DOSYASI = Path(__file__).with_name('rekor_dalga.txt')


def renk(kod):
    return color.hex(kod)


def ses(tip):
    if not ursfx:
        return
    if tip == 'ates':
        ursfx([(0, 1), (.04, .8), (.08, .5), (.18, .2), (.3, 0)], volume=.5, wave='noise', pitch=-12, speed=2)
    elif tip == 'vur':
        ursfx([(0, 0), (.04, .7), (.12, .4), (.24, .15), (.4, 0)], volume=.35, wave='sine', pitch=4, speed=1.5)
    elif tip == 'bos':
        ursfx([(0, .5), (.01, .4), (.02, .3), (.03, .2), (.05, 0)], volume=.4, wave='square', pitch=-24, speed=2)


def rekor_oku():
    try:
        return int(SKOR_DOSYASI.read_text())
    except (OSError, ValueError):
        return 0


# 1.mp3 bu dosyayla aynı klasörde olmalı
SILAH_SESI = Path(__file__).with_name('1.mp3')
SES_SURESI = .6
silah_sesi = Audio(SILAH_SESI, autoplay=False) if SILAH_SESI.exists() else None
if not silah_sesi:
    print('1.mp3 bulunamadı, hazır ses kullanılacak:', SILAH_SESI)


# ---------------- SAHNE ----------------
def kutu(pos, olcek, kod, carpisma=True):
    return Entity(model='cube', position=pos, scale=olcek, color=renk(kod),
                  texture='white_cube', texture_scale=(max(olcek[0], olcek[2]), olcek[1]),
                  collider='box' if carpisma else None)


kutu((0, -.5, 15), (34, 1, 52), '#8a7a62')              # zemin
kutu((0, 4, 40), (34, 10, 1), '#5b4a3a')                # arka duvar
kutu((-17, 3, 15), (1, 8, 52), '#6e7b63')               # sol duvar
kutu((17, 3, 15), (1, 8, 52), '#6e7b63')                # sağ duvar
kutu((0, 3, -11), (34, 8, 1), '#6e7b63')                # arkadaki duvar
for x, z in [(-13, 12), (12, 18), (-10, 27), (13, 32), (-14, 35)]:
    kutu((x, .75, z), (1.5, 1.5, 1.5), '#a0703c')
    kutu((x + .3, 2, z), (1, 1, 1), '#b8854a')

Sky(color=renk('#87b5e0'))

# siper modunun engelleri (diğer modda kapalı)
siperler = [kutu((x, .7, 3), (3.5, 1.4, .7), '#9c8b62') for x in (-10, -3.5, 3.5, 10)]
siperler += [kutu((x, .55, 20), (4, 1.1, .7), '#6d6248') for x in (-11, -4, 4, 11)]

# ---------------- ANİMASYON YÖNETİCİSİ ----------------
class AnimasyonYonetici:
    def __init__(self):
        self.sarsinti_suresi = 0.0
        self.sarsinti_siddeti = 0.0
        self.parcaciklar = []
        self.dalga_banner_timer = 0.0
        self.aktif_dalga = 1

    def sarsinti_baslat(self, sure=0.25, siddet=0.15):
        """Hasar alma veya büyük bir patlama anında kamerayı sarsar."""
        self.sarsinti_suresi = sure
        self.sarsinti_siddeti = siddet

    def dalga_gecisi_tetikle(self, yeni_dalga):
        """rekor_dalga.txt mantığına uygun yeni dalga bildirimi animasyonu."""
        self.aktif_dalga = yeni_dalga
        self.dalga_banner_timer = 2.0  # 2 saniye ekranda kalıp yumuşakça kaybolur

    def patlama_olustur(self, x, y, z, adet=12):
        """3D uzayda merkezden dışa saçılan basit parçacık vektörleri üretir."""
        for _ in range(adet):
            hiz = [
                random.uniform(-3.0, 3.0),
                random.uniform(1.0, 5.0),
                random.uniform(-3.0, 3.0),
            ]
            self.parcaciklar.append({
                "pos": [x, y, z],
                "vel": hiz,
                "omur": random.uniform(0.4, 0.9)
            })

    def guncelle(self, dt):
        # Kamera sarsıntı ofseti hesaplama
        ofset = [0.0, 0.0, 0.0]
        if self.sarsinti_suresi > 0:
            self.sarsinti_suresi -= dt
            s = self.sarsinti_siddeti * max(0.0, self.sarsinti_suresi / 0.25)
            ofset = [random.uniform(-s, s), random.uniform(-s, s), 0.0]

        # Parçacıkları yerçekimi ile güncelleme
        for p in self.parcaciklar[:]:
            p["vel"][1] -= 9.8 * dt  # Yerçekimi
            p["pos"][0] += p["vel"][0] * dt
            p["pos"][1] += p["vel"][1] * dt
            p["pos"][2] += p["vel"][2] * dt
            p["omur"] -= dt
            if p["omur"] <= 0:
                self.parcaciklar.remove(p)

        # Dalga banner zamanlayıcısı
        if self.dalga_banner_timer > 0:
            self.dalga_banner_timer = max(0.0, self.dalga_banner_timer - dt)

        return ofset

anim = AnimasyonYonetici()
# parçacıklar her seferinde yeniden yaratılmaz, bu havuz tekrar kullanılır (FPS için)
havuz = [Entity(model='cube', scale=.14, color=renk(('#c01515', '#ff8c1a', '#7a0c0c')[i % 3]), enabled=False)
         for i in range(60)]
banner = Text(position=(0, .28), origin=(0, 0), enabled=False)


def animasyon_guncelle():
    dt = min(time.dt, .05)
    camera.position = Vec3(*anim.guncelle(dt))
    del anim.parcaciklar[:-len(havuz)]
    for i, e in enumerate(havuz):
        e.enabled = i < len(anim.parcaciklar)
        if e.enabled:
            x, y, z = anim.parcaciklar[i]['pos']
            e.position = (x, max(y, .07), z)
            e.rotation_y += 500 * dt
    t = anim.dalga_banner_timer
    banner.enabled = t > 0
    if t > 0:
        banner.scale = 3 + max(0, t - 1.7) * 8          # büyükten küçülerek girer
        banner.color = color.rgba(1, .8, .15, min(t, 1))  # son saniyede solar


def animasyon_sifirla():
    anim.parcaciklar.clear()
    anim.sarsinti_suresi = anim.dalga_banner_timer = 0.0


# ---------------- AKSİYON ANİMASYONU ----------------
class AksiyonAnimasyon:
    def __init__(self):
        self.yuzer_yazilar = []
        self.geri_tepme = 0.0
        self.zaman = 0.0

    def yazi_ekle(self, metin, x, y, z, sure=1.0):
        """Ekranda veya 3D uzayda yukarı doğru süzülüp kaybolan skor/hasar yazısı."""
        self.yuzer_yazilar.append({
            "metin": metin,
            "pos": [x, y, z],
            "omur": sure,
            "max_omur": sure
        })

    def geri_tepme_tetikle(self, siddet=0.18):
        """Ateş etme veya vuruş anında anlık geri tepme başlatır."""
        self.geri_tepme = siddet

    def guncelle(self, dt):
        self.zaman += dt

        # Geri tepmeyi yumuşakça sıfıra döndür (sönümleme)
        self.geri_tepme *= math.exp(-12.0 * dt)
        if self.geri_tepme < 0.001:
            self.geri_tepme = 0.0

        # Yüzen yazıları yukarı taşı ve şeffaflığını (alpha) hesapla
        for yazi in self.yuzer_yazilar[:]:
            yazi["pos"][1] += 1.5 * dt  # Yukarı yükselme hızı
            yazi["omur"] -= dt
            yazi["alpha"] = max(0.0, yazi["omur"] / yazi["max_omur"])
            if yazi["omur"] <= 0:
                self.yuzer_yazilar.remove(yazi)

        # Oyuncuya/kameraya uygulanacak Z ekseni ofseti ve hafif nefes alma efekti
        nefes = math.sin(self.zaman * 2.5) * 0.02
        return self.geri_tepme, nefes

aksiyon = AksiyonAnimasyon()
yazi_havuzu = [Text(parent=scene, origin=(0, 0), scale=12, billboard=True, enabled=False) for _ in range(14)]
kombo_yazi = Text(position=(0, .36), origin=(0, 0), scale=1.8, color=color.orange)
duyuru = Text(position=(0, .1), origin=(0, 0), scale=1.7, color=color.orange, enabled=False)
GERI_TEPME = [.14, .32, .08, .4]      # tabanca, pompalı, makineli, keskin
KOMBO_SURE = 3.5


def suzulen(metin, nokta, renk_):
    aksiyon.yazi_ekle(metin, nokta[0], nokta[1], nokta[2], .9)
    aksiyon.yuzer_yazilar[-1]['renk'] = renk_
    del aksiyon.yuzer_yazilar[:-len(yazi_havuzu)]


def aksiyon_guncelle():
    tepme, nefes = aksiyon.guncelle(min(time.dt, .05))
    tutucu.z = -tepme
    tutucu.y = nefes * .6
    camera.rotation_x = -tepme * 9
    for i, t in enumerate(yazi_havuzu):
        t.enabled = i < len(aksiyon.yuzer_yazilar)
        if t.enabled:
            y = aksiyon.yuzer_yazilar[i]
            yaz(t, y['metin'])
            t.position = Vec3(*y['pos'])
            r = y['renk']
            t.color = color.rgba(r[0], r[1], r[2], y.get('alpha', 1))


def aksiyon_sifirla():
    aksiyon.yuzer_yazilar.clear()
    aksiyon.geri_tepme = 0.0
    camera.rotation_x = 0
    for t in yazi_havuzu:
        t.enabled = False
    kombo_yazi.enabled = duyuru.enabled = False


# ---------------- OYUNCU ve SİLAHLAR ----------------
player = FirstPersonController(position=(0, 0, 0), speed=7)
player.gravity = 0                # düşme yok: haritanın altına geçilemez
player.jump = lambda: None


def yaz(yazi, metin):
    """Yazıyı sadece değişince yeniden çiz (kasmayı önler)."""
    if getattr(yazi, 'son', None) != metin:
        yazi.son = metin
        yazi.text = metin

# ad, fiyat, hasar, şarjör, atış arası, doldurma, saçma sayısı, dağılma, otomatik, nişan fov
SILAHLAR = [
    ('Tabanca',  0,    1,  12, .22, 1.1, 1, 0,    False, 60),
    ('Pompalı',  600,  1,  6,  .8,  1.8, 8, .06,  False, 65),
    ('Makineli', 1500, 1,  30, .09, 1.6, 1, .02,  True,  60),
    ('Keskin',   2500, 15, 5,  1.1, 2.0, 1, 0,    False, 22),
]
# her silahın parçaları: (ölçek, konum, renk)
MODELLER = [
    [((.13, .15, .55), (0, 0, 0), '#2b2b30'), ((.07, .07, .35), (0, .03, .4), '#55555c'),
     ((.11, .28, .14), (0, -.18, -.15), '#4a2f1d')],
    [((.14, .13, .6), (0, 0, 0), '#3a3a40'), ((.09, .09, .65), (0, .03, .55), '#77777f'),
     ((.15, .11, .25), (0, -.07, .4), '#8a5a2b'), ((.12, .18, .4), (0, -.07, -.45), '#8a5a2b')],
    [((.14, .18, .7), (0, 0, 0), '#3f5a3a'), ((.07, .07, .4), (0, .03, .5), '#222222'),
     ((.1, .36, .15), (0, -.25, .1), '#1c1c1c'), ((.11, .14, .3), (0, -.04, -.45), '#222222')],
    [((.11, .13, .7), (0, 0, 0), '#6b4a2a'), ((.05, .05, .9), (0, .03, .75), '#333338'),
     ((.09, .09, .4), (0, .16, 0), '#111114'), ((.12, .2, .35), (0, -.07, -.45), '#6b4a2a')],
]

tutucu = Entity(parent=camera)                  # geri tepme + nefes
silah = Entity(parent=tutucu, position=(.45, -.4, .9))
gorunumler = []
for parcalar in MODELLER:
    g = Entity(parent=silah)
    for olcek, pos, kod in parcalar:
        Entity(parent=g, model='cube', scale=olcek, position=pos, color=renk(kod))
    gorunumler.append(g)
alev = Entity(parent=silah, model='sphere', scale=.16, position=(0, .03, .9),
              color=renk('#ffcc33'), enabled=False)

# ---------------- KARAMBİT ----------------
def hilal(ebeveyn, noktalar, kod, z=0):
    """(dış_x, dış_y, iç_x, iç_y) listesinden kıvrık bıçak ağzı çizer."""
    kose, ucgen = [], []
    for dx, dy, ix, iy in noktalar:
        kose += [Vec3(dx, dy, z), Vec3(ix, iy, z)]
    for i in range(0, len(kose) - 2, 2):
        ucgen += [i, i + 1, i + 2, i + 1, i + 3, i + 2]
    return Entity(parent=ebeveyn, model=Mesh(vertices=kose, triangles=ucgen), color=renk(kod), double_sided=True)


BICAK_SURE = .42
bicak = Entity(parent=camera, position=(.4, -.2, .8), enabled=False)
AGIZ = [(-.05, .05, .05, .05), (-.08, .15, .04, .13), (-.085, .25, .0, .19),
        (-.06, .34, -.04, .25), (-.01, .41, -.09, .30), (.07, .45, .07, .45)]
hilal(bicak, AGIZ, '#aeb8c4')
hilal(bicak, [(dx, dy, dx + (ix - dx) * .3, dy + (iy - dy) * .3) for dx, dy, ix, iy in AGIZ], '#ffffff', z=-.004)
Entity(parent=bicak, model='cube', scale=(.11, .22, .06), position=(0, -.06, 0), color=renk('#17171b'))
for y in (-.02, -.09):
    Entity(parent=bicak, model='cube', scale=(.113, .025, .063), position=(0, y, 0), color=renk('#c62828'))
for x, y, g, b in ((-.04, -.2, .025, .08), (.04, -.2, .025, .08), (0, -.235, .1, .025), (0, -.17, .1, .025)):
    Entity(parent=bicak, model='cube', scale=(g, b, .03), position=(x, y, 0), color=renk('#8d949e'))   # parmak halkası
Entity(parent=bicak, model='cube', scale=(.16, .1, .11), position=(.01, -.08, .03), color=renk('#c99572'))   # el
Entity(parent=bicak, model='cube', scale=(.13, .4, .12), position=(.09, -.3, .05), rotation_z=-28,
       color=renk('#2f3b2f'))                                                                        # kol

# ---------------- ARAYÜZ ----------------
durum_yazi = Text(position=window.top_left + Vec2(.02, -.02), scale=1.5)
dalga_yazi = Text(position=(0, .46), origin=(0, 0), scale=2)
mermi_yazi = Text(position=window.bottom_right + Vec2(-.48, .1), scale=1.6)
dukkan_yazi = Text(position=window.bottom_left + Vec2(.02, .26), scale=1)
fps_yazi = Text(position=window.top_right + Vec2(-.16, -.02), scale=1.1)
orta_yazi = Text(position=(0, .2), origin=(0, 0), scale=2)
kirmizi = Entity(parent=camera.ui, model='quad', scale=(2, 1), color=color.rgba(1, 0, 0, 0), z=1)
Text('Sol tık: ateş | Sağ tık: nişan | R: doldur | C: eğil | V: karambit | G: bomba | 1-4: silah | H: can | N: dalga | M: menü | ESC: duraklat',
     position=(0, -.47), origin=(0, 0), scale=.8)


class _Parcacik(Entity):
    def __init__(self):
        super().__init__(model='cube', enabled=False)

    def update(self):
        dt = time.dt
        self.omur -= dt
        if self.omur <= 0:
            self.enabled = False
            return
        self.v.y -= 15 * dt
        self.position += self.v * dt
        self.rotation_y += 400 * dt


# parçacıklar baştan bir kere yaratılır, sonra tekrar tekrar kullanılır
parca_havuzu = [_Parcacik() for _ in range(90)]
parca_sirasi = 0


def Parca(pos, renk_):
    global parca_sirasi
    p = parca_havuzu[parca_sirasi]
    parca_sirasi = (parca_sirasi + 1) % len(parca_havuzu)
    p.position, p.color, p.scale = pos, renk_, random.uniform(.06, .18)
    p.v = Vec3(random.uniform(-4, 4), random.uniform(0, 6), random.uniform(-4, 1))
    p.omur = .7
    p.enabled = True


class _UcanYazi(Entity):
    def __init__(self):
        super().__init__()
        self.yazi = Text(origin=(0, 0), scale=1.8, enabled=False)
        self.kalan = 0

    def update(self):
        if self.kalan <= 0:
            return
        self.kalan -= time.dt
        self.yazi.y = min(.18, self.yazi.y + .2 * time.dt)
        if self.kalan <= 0:
            self.yazi.enabled = False


ucan_yazilar = [_UcanYazi() for _ in range(6)]
ucan_sira = 0


def yazi_ucur(metin, renk_):
    global ucan_sira
    u = ucan_yazilar[ucan_sira]
    ucan_sira = (ucan_sira + 1) % len(ucan_yazilar)
    yaz(u.yazi, metin)
    u.yazi.position = (random.uniform(-.05, .05), .05)
    u.yazi.color = renk_
    u.yazi.enabled = True
    u.kalan = .65


# ---------------- ZOMBİ (Blender modelinin Ursina uyarlaması) ----------------
# küp yüzleri: (normal, u, v, gölge tonu)
YUZLER = [((0, 0, -1), (1, 0, 0), (0, 1, 0), 1.0), ((0, 0, 1), (1, 0, 0), (0, 1, 0), .7),
          ((-1, 0, 0), (0, 0, 1), (0, 1, 0), .8), ((1, 0, 0), (0, 0, 1), (0, 1, 0), .85),
          ((0, 1, 0), (1, 0, 0), (0, 0, 1), 1.12), ((0, -1, 0), (1, 0, 0), (0, 0, 1), .55)]


model_deposu = {}


def birlestir(ebeveyn, kutular):
    """Bir eklemdeki tüm kutuları tek çizimde toplar (FPS için)."""
    anahtar = str(kutular)
    if anahtar in model_deposu:
        return Entity(parent=ebeveyn, model=deepcopy(model_deposu[anahtar]), double_sided=True)
    kose, ucgen, renkler = [], [], []
    for kod, olcek, pos in kutular:
        ana = renk(kod)
        o = (olcek,) * 3 if isinstance(olcek, (int, float)) else olcek
        for n, u, v, ton in YUZLER:
            i = len(kose)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                kose.append(Vec3(*[pos[k] + (n[k] + a * u[k] + b * v[k]) * o[k] / 2 for k in range(3)]))
                renkler.append(color.rgba(min(ana[0] * ton, 1), min(ana[1] * ton, 1), min(ana[2] * ton, 1), 1))
            ucgen += [i, i + 1, i + 2, i, i + 2, i + 3]
    model_deposu[anahtar] = Mesh(vertices=kose, triangles=ucgen, colors=renkler)
    return Entity(parent=ebeveyn, model=deepcopy(model_deposu[anahtar]), double_sided=True)


def poz(govde=0, don=0, kafa=0, sag=0, sag_on=0, sol=0, sol_on=0):
    return {'govde': (govde, don, 0), 'kafa': (kafa, -don * .7, 6),
            'omuz_r': (sag, 0, 6), 'dirsek_r': (sag_on, 0, 0),
            'omuz_l': (sol, 0, -8), 'dirsek_l': (sol_on, 0, 0)}


# (saniye, poz) anahtar kareleri. Pozitif açı kolu öne kaldırır.
BEKLE = poz(govde=-10, kafa=6, sag=10, sag_on=15, sol=65, sol_on=15)
NISAN = poz(govde=-9, don=10, kafa=8, sag=88, sag_on=4, sol=68, sol_on=30)
CEKME = [(0, BEKLE),
         (.6, poz(govde=-14, don=-12, sag=-20, sag_on=50, sol=30, sol_on=40)),
         (1.3, poz(govde=-8, don=8, sag=55, sag_on=38, sol=52, sol_on=45)),
         (2.0, NISAN)]
ATES = [(0, NISAN),
        (.35, NISAN),
        (.45, poz(govde=5, don=14, kafa=18, sag=112, sag_on=26, sol=60, sol_on=38)),
        (.95, NISAN)]
VURMA = [(0, NISAN),
         (.45, poz(govde=-4, don=32, sag=140, sag_on=45, sol=45, sol_on=40)),
         (.7, poz(govde=-22, don=-32, kafa=14, sag=55, sag_on=15, sol=35, sol_on=55)),
         (1.4, NISAN)]


# can, hız, boy, saldırı hasarı, para, silahlı mı, cilt, gömlek
TURLER = {
    'normal':  (3, 2.2, 1.2, 12, 50, False, '#7fa06a', '#4d6b62'),
    'kosucu':  (2, 5.0, 1.0, 8, 70, False, '#c2b280', '#a34a28'),
    'silahli': (4, 2.0, 1.25, 8, 100, True, '#7d9aa6', '#3f3f63'),
    'tank':    (14, 1.4, 1.75, 28, 200, False, '#8d7ab0', '#2f2f2f'),
    'patron':  (60, 1.6, 2.4, 25, 1000, True, '#b0453c', '#1a1a1a'),
}


class Zombi(Entity):
    def __init__(self, tur, dalga):
        can, hiz, boy, self.guc, self.odul, self.silahli, CILT, GOMLEK = TURLER[tur]
        super().__init__(position=(random.uniform(-14, 14), 0, random.uniform(30, 37)), scale=boy)
        self.tur, self.boy = tur, boy
        self.can = can + (dalga - 1) // 3
        self.hiz = hiz * random.uniform(.9, 1.15)
        self.menzil = random.uniform(9, 14) if self.silahli else .9 + boy * .7
        self.olu = False
        self.nokta = None
        if oyun.mod == 'siper':
            self.nokta = Vec3(random.uniform(-14, 14), 0, random.uniform(21.5, 30))
        self.vurulacak = []

        PANT, BOT, KAN = '#38405c', '#3a2a20', '#8c0f0f'

        def eklem(ebeveyn, pos):
            return Entity(parent=ebeveyn, position=pos)

        def isabet_alani(ebeveyn, olcek, pos, bolge):
            e = Entity(parent=ebeveyn, scale=olcek, position=pos)
            e.collider = BoxCollider(e, size=Vec3(1, 1, 1))
            e.zombi, e.bolge = self, bolge
            self.vurulacak.append(e)

        self.govde = eklem(self, (0, .95, 0))
        isabet_alani(self.govde, (.38, .55, .23), (0, .28, 0), 'govde')
        birlestir(self.govde, [(GOMLEK, (.38, .52, .23), (0, .27, 0)), (BOT, (.39, .07, .25), (0, .01, 0)),
                               (KAN, (.13, .1, .02), (-.07, .38, -.12)), (KAN, (.09, .06, .02), (.06, .17, -.12)),
                               (CILT, (.11, .1, .11), (0, .56, 0))])

        self.kafa = eklem(self.govde, (0, .6, 0))
        isabet_alani(self.kafa, (.27, .3, .27), (0, .13, 0), 'kafa')
        yuz = [(CILT, (.24, .27, .23), (0, .13, 0)), ('#3d5230', (.2, .035, .04), (0, .19, -.12)),
               ('#190805', (.11, .05, .02), (0, .05, -.116))]
        for x in (-.05, .05):
            yuz += [('#170d0a', (.065, .055, .02), (x, .145, -.116)), ('#f4ff5a', .03, (x, .145, -.13))]
        yuz += [('#d8c98c', (.015, .022, .01), (i * .02, .064, -.128)) for i in range(-2, 3)]
        birlestir(self.kafa, yuz)

        for yon, ad in ((-1, 'r'), (1, 'l')):
            omuz = eklem(self.govde, (.25 * yon, .48, 0))
            birlestir(omuz, [(GOMLEK, (.12, .3, .12), (0, -.13, 0))])
            dirsek = eklem(omuz, (0, -.28, 0))
            kol = [(CILT, (.095, .27, .095), (0, -.13, 0)), (CILT, (.09, .1, .08), (0, -.31, 0))]
            if ad == 'l':        # kol saati
                kol += [('#241a12', (.112, .05, .112), (0, -.22, 0)), ('#d5d9de', (.085, .085, .025), (0, -.22, -.062)),
                        ('#0a1018', (.066, .066, .01), (0, -.22, -.077)), ('#7dffb0', (.008, .03, .004), (0, -.207, -.084))]
            elif self.silahli:
                kol += [('#1b1c20', (.05, .08, .14), (0, -.33, .02)), ('#6b727c', (.06, .26, .075), (0, -.42, -.05)),
                        ('#111111', (.03, .04, .03), (0, -.56, -.05))]
            birlestir(dirsek, kol)
            setattr(self, 'omuz_' + ad, omuz)
            setattr(self, 'dirsek_' + ad, dirsek)

        if self.silahli:
            self.alev_z = Entity(parent=self.dirsek_r, model='cube', color=renk('#ffb020'),
                                 scale=(.14, .2, .14), position=(0, -.68, -.05), enabled=False)

        for yon in (-1, 1):
            kalca = eklem(self, (.11 * yon, .95, 0))
            isabet_alani(kalca, (.16, .9, .16), (0, -.45, 0), 'govde')
            birlestir(kalca, [(PANT, (.15, .48, .15), (0, -.23, 0)), (PANT, (.125, .42, .125), (0, -.66, 0)),
                              (BOT, (.15, .11, .26), (0, -.89, -.05))])
            setattr(self, 'kalca_r' if yon < 0 else 'kalca_l', kalca)

        self.durum, self.t, self.adim = 'cik', 0, 0
        self.cikis_suresi = 2.8 if tur == 'patron' else 1.3
        self.toprak = 0
        self.y = -1.9 * boy
        self.olaylar = set()
        self.uygula(BEKLE, BEKLE, 0)

    def uygula(self, a, b, k):
        for ad, aci in a.items():
            getattr(self, ad).rotation = lerp(Vec3(*aci), Vec3(*b[ad]), k)

    def oynat(self, kareler):
        for (t0, a), (t1, b) in zip(kareler, kareler[1:]):
            if self.t <= t1:
                k = clamp((self.t - t0) / (t1 - t0), 0, 1)
                self.uygula(a, b, k * k * (3 - 2 * k))
                return False
        return True

    def gec(self, durum):
        self.durum, self.t = durum, 0
        self.olaylar.clear()

    def bir_kez(self, an):
        if self.t >= an and an not in self.olaylar:
            self.olaylar.add(an)
            return True
        return False

    def update(self):
        if oyun.bitti or self.olu:
            return
        self.t += time.dt
        fark = Vec3(player.x - self.x, 0, player.z - self.z)
        mesafe = fark.length()
        self.rotation_y = math.degrees(math.atan2(-fark.x, -fark.z))
        if self.durum == 'cik':
            k = clamp(self.t / self.cikis_suresi, 0, 1)
            self.y = -1.9 * self.boy * (1 - k) ** 2
            kivranma = math.sin(self.t * 14) * (1 - k)
            self.omuz_r.rotation_x = 160 - 150 * k * k + kivranma * 30     # kollar havada
            self.omuz_l.rotation_x = 160 - 95 * k * k - kivranma * 30
            self.govde.rotation_z = kivranma * 14
            self.toprak -= time.dt
            if self.toprak <= 0:
                self.toprak = .18
                for _ in range(3):
                    Parca(Vec3(self.x + random.uniform(-.4, .4), .1, self.z + random.uniform(-.4, .4)),
                          renk('#5a3d22'))
            if k >= 1:
                self.y = 0
                self.govde.rotation_z = 0
                if self.tur == 'patron':
                    anim.sarsinti_baslat(.5, .3)
                self.gec('yuru')
        elif self.durum == 'yuru':
            self.adim += time.dt * self.hiz * 2.2
            s = math.sin(self.adim)
            self.kalca_l.rotation_x = s * 30
            self.kalca_r.rotation_x = -s * 30
            self.govde.rotation_z = s * 4
            yol = fark if self.nokta is None else self.nokta - self.position
            self.position += yol.normalized() * self.hiz * min(time.dt, .05)
            vardi = mesafe <= self.menzil if self.nokta is None else yol.length() < .4
            if vardi:
                self.kalca_l.rotation_x = self.kalca_r.rotation_x = 0
                self.gec('cek' if self.silahli else 'vur')
        elif self.durum == 'cek':
            if self.oynat(CEKME):
                self.gec('ates')
        elif self.durum == 'ates':
            if self.bir_kez(.4):
                self.ates_et()
            if self.oynat(ATES):
                self.gec('yuru' if self.nokta is None and mesafe > self.menzil + 4 else 'ates')
                if self.durum == 'ates':
                    self.t = -random.uniform(.6, 2.2)     # ateşler arası bekleme
        elif self.durum == 'vur':
            if self.bir_kez(.68) and mesafe <= self.menzil + .6 and not self.silahli:
                oyun.hasar_al(self.guc)
            if self.oynat(VURMA):
                self.gec('yuru' if mesafe > self.menzil else 'vur')

    def ates_et(self):
        ses('ates')
        self.alev_z.enabled = True
        invoke(setattr, self.alev_z, 'enabled', False, delay=.08)
        goz = self.world_position + Vec3(0, 1.45 * self.boy, 0)
        yol = camera.world_position - goz
        yoksay = [player] + [e for z in oyun.zombiler for e in z.vurulacak]
        engel = raycast(goz, yol.normalized(), distance=yol.length() - .2, ignore=yoksay)
        if engel.hit:                     # siper mermiyi tuttu
            Parca(engel.world_point, renk('#c9b79c'))
        elif random.random() < .55:
            oyun.hasar_al(self.guc)

    def hasar(self, miktar, nokta):
        for _ in range(4):
            Parca(nokta, renk('#a01010'))
        ses('vur')
        self.can -= miktar
        suzulen(f'-{miktar}', nokta, color.yellow if oyun.vurus_tipi == 'kafa' else color.white)
        if self.can > 0:
            return
        oyun.para += self.odul
        oyun.oldurulen += 1
        buyuk = self.tur in ('tank', 'patron')
        anim.patlama_olustur(self.x, 1.1 * self.boy, self.z, 36 if buyuk else 14)
        if buyuk:
            anim.sarsinti_baslat(.4, .25)
        suzulen(f'+{self.odul}$', self.position + Vec3(0, 2 * self.boy, 0), color.lime)
        oyun.les_kombosu()
        if random.random() < .22:
            oyun.ganimetler.append(Ganimet(self.position))
        if oyun.vurus_tipi == 'kafa' and not buyuk:
            UcanKafa(self.kafa)
        self.kaldir()

    def kaldir(self):
        self.olu = True
        for e in self.vurulacak:
            e.collider = None
        self.animate_rotation_x(88, duration=.6, curve=curve.in_quad)
        self.animate_y(.2, duration=.6)
        if self in oyun.zombiler:
            oyun.zombiler.remove(self)
        destroy(self, delay=1.6)


# ---------------- BOMBA, VARİL, GANİMET ----------------
def patlat(nokta, guc=12, yaricap=6):
    anim.patlama_olustur(nokta[0], nokta[1], nokta[2], 40)
    anim.sarsinti_baslat(.45, .25)
    if ursfx:
        ursfx([(0, 1), (.08, .8), (.2, .5), (.35, .2), (.5, 0)], volume=.8, wave='noise', pitch=-24, speed=1.2)
    top = Entity(model='sphere', position=nokta, scale=.5, color=renk('#ff9f1c'))
    top.animate_scale(yaricap, duration=.18)
    destroy(top, delay=.2)
    for z in oyun.zombiler[:]:
        if distance(z.world_position + Vec3(0, z.boy, 0), nokta) <= yaricap:
            oyun.vurus_tipi = 'mermi'
            z.hasar(guc, z.world_position + Vec3(0, 1.3 * z.boy, 0))
    if distance(player.position + Vec3(0, 1, 0), nokta) < yaricap * .6:
        oyun.hasar_al(15)
    for v in variller:                    # zincirleme patlama
        if v.enabled and not v.yaniyor and distance(v.position, nokta) <= yaricap:
            v.atesle()


class Varil(Entity):
    def __init__(self, x, z):
        super().__init__(model='cube', position=(x, .7, z), scale=(.9, 1.4, .9), color=renk('#c62828'))
        self.collider = BoxCollider(self, size=Vec3(1, 1, 1))
        for y in (-.25, .25):
            Entity(parent=self, model='cube', scale=(1.04, .1, 1.04), y=y, color=renk('#ffd21f'))
        self.yaniyor = False

    def atesle(self):
        if not self.yaniyor:
            self.yaniyor = True
            self.kalan = .15

    def yenile(self):
        self.yaniyor = False
        self.enabled = True

    def update(self):
        if self.yaniyor and not oyun.bitti:
            self.kalan -= time.dt
            if self.kalan <= 0:
                self.enabled = False
                patlat(self.position)


class Bomba(Entity):
    def __init__(self):
        super().__init__(model='sphere', scale=.3, color=renk('#35502f'),
                         position=camera.world_position + camera.forward * .8)
        self.v = camera.forward * 17 + Vec3(0, 4, 0)
        self.fitil = 1.5

    def update(self):
        if oyun.bitti:
            return
        dt = min(time.dt, .05)
        self.v.y -= 16 * dt
        adim = self.v * dt
        engel = raycast(self.position, adim.normalized(), distance=adim.length() + .15, ignore=(self, player))
        if engel.hit and not getattr(engel.entity, 'zombi', None):
            self.v = Vec3(-self.v.x * .3, abs(self.v.y) * .3, -self.v.z * .3)
        else:
            self.position += adim
        if self.y < .15:
            self.y = .15
            self.v = Vec3(self.v.x * .6, abs(self.v.y) * .35, self.v.z * .6)
        self.x, self.z = clamp(self.x, -16, 16), clamp(self.z, -10, 39)
        self.fitil -= dt
        if self.fitil <= 0:
            oyun.bombalar.remove(self)
            nokta = Vec3(*self.position)   # silmeden önce konumu al
            destroy(self)
            patlat(nokta)


class Ganimet(Entity):
    TURLER = {'can': '#3ddc5a', 'bomba': '#35502f', 'para': '#ffd21f'}

    def __init__(self, konum):
        self.tur = random.choice(list(self.TURLER))
        super().__init__(model='cube', position=(konum[0], .6, konum[2]), scale=.5,
                         color=renk(self.TURLER[self.tur]))
        self.omur = 20

    def update(self):
        if oyun.bitti:
            return
        self.rotation_y += 120 * time.dt
        self.omur -= time.dt
        alindi = distance_xz(self.position, player.position) < 1.6
        if alindi:
            if self.tur == 'can':
                oyun.can = min(100, oyun.can + 25)
                yazi_ucur('+25 CAN', color.lime)
            elif self.tur == 'bomba':
                oyun.bomba += 1
                yazi_ucur('+1 BOMBA', color.white)
            else:
                oyun.para += 150
                yazi_ucur('+150$', color.yellow)
        if alindi or self.omur <= 0:
            oyun.ganimetler.remove(self)
            destroy(self)


variller = [Varil(x, z) for x, z in [(-8, 12), (7, 15), (-2, 24), (3, 25), (11, 27)]]


# ---------------- SİNEMATİK ANİMASYONLAR ----------------
class UcanKafa(Entity):
    """Kafadan vurulan zombinin kafası dönerek fırlar ve sekerek düşer."""
    def __init__(self, kafa):
        super().__init__()
        self.kafa = kafa
        kafa.world_parent = scene
        yon = Vec3(camera.forward.x, 0, camera.forward.z).normalized()
        self.v = yon * random.uniform(3, 6) + Vec3(random.uniform(-2, 2), random.uniform(5, 7), 0)
        self.omur = 2.2

    def update(self):
        dt = min(time.dt, .05)
        self.v.y -= 16 * dt
        self.kafa.position += self.v * dt
        self.kafa.rotation_x += 620 * dt
        self.kafa.rotation_z += 280 * dt
        if self.kafa.y < .1:
            self.kafa.y = .1
            self.v = Vec3(self.v.x * .6, abs(self.v.y) * .4, self.v.z * .6)
        self.omur -= dt
        if self.omur <= 0:
            destroy(self.kafa)
            destroy(self)


seritler = [Entity(parent=camera.ui, model='quad', color=color.black, scale=(2.2, .13), y=y, z=.5,
                   enabled=False) for y in (.57, -.57)]
patron_yazi = Text(position=(0, .2), origin=(0, 0), scale=3.5, color=color.red, enabled=False)


def sinematik_bitir():
    for e in seritler + [patron_yazi]:
        e.enabled = False


def patron_girisi():
    for e, disari in zip(seritler, (.57, -.57)):
        e.enabled = True
        e.y = disari
        e.animate_y(disari * .79, duration=.4, curve=curve.out_back)
    patron_yazi.enabled = True
    patron_yazi.text = 'PATRON GELİYOR'
    patron_yazi.scale = 10
    patron_yazi.animate_scale(3.5, duration=.35, curve=curve.in_expo)
    oyun.sinematik_kalan = 3.0
    anim.sarsinti_baslat(1.2, .12)
    if ursfx:
        ursfx([(0, 0), (.2, .8), (.5, .6), (.9, .3), (1.4, 0)], volume=.8, wave='noise', pitch=-30, speed=1)


# ---------------- OYUN MANTIĞI ----------------
def dalga_listesi(n):
    havuz = ['normal'] * 5
    if n >= 2: havuz += ['kosucu'] * 3
    if n >= 3: havuz += ['silahli'] * 2
    if n >= 4: havuz += ['tank']
    liste = [random.choice(havuz) for _ in range(3 + n * 2)]
    if n % 5 == 0:
        liste.append('patron')
    return liste


class Oyun(Entity):
    def __init__(self):
        super().__init__()
        self.zombiler = []
        self.bombalar, self.ganimetler = [], []
        self.bomba = 0
        self.fps_sure = self.fps_kare = 0
        self.sinematik_kalan = 0
        self.rekor = rekor_oku()
        self.ses_kalan = 0
        self.seri = self.seri_kalan = self.duyuru_kalan = 0
        self.bicak_t = 0
        self.bicak_vurdu = True
        self.no = 0
        self.bitti = True
        self.mod = 'dalga'

    def sahayi_temizle(self):
        self.sinematik_kalan = 0
        sinematik_bitir()
        for e in self.bombalar + self.ganimetler:
            destroy(e)
        self.bombalar.clear()
        self.ganimetler.clear()
        for v in variller:
            v.yenile()

    def bomba_at(self):
        if self.bomba > 0:
            self.bomba -= 1
            self.bombalar.append(Bomba())
        else:
            yazi_ucur('BOMBA YOK', color.orange)

    def menu(self):
        self.sahayi_temizle()
        self.bitti = True
        animasyon_sifirla()
        aksiyon_sifirla()
        for z in self.zombiler[:]:
            z.kaldir()
        for yazi in (durum_yazi, dalga_yazi, mermi_yazi, dukkan_yazi):
            yaz(yazi, '')
        camera.fov = 90
        yaz(orta_yazi, 'ZOMBİ POLİGONU\n\n[1] Dalga Modu: zombiler üstüne gelir\n'
                       '[2] Siper Modu: uzaktan silahlı çatışma (C: eğil)')

    def basla(self, mod=None):
        self.mod = mod or self.mod
        for s_ in siperler:
            s_.enabled = self.mod == 'siper'
        animasyon_sifirla()
        player.rotation_y = 0
        player.camera_pivot.rotation_x = 0
        for z in self.zombiler[:]:
            z.kaldir()
        player.position = (0, 0, 0)
        self.can, self.para, self.oldurulen, self.dalga = 100, 0, 0, 0
        self.sahip = {0}
        self.mermiler = [w[3] for w in SILAHLAR]
        self.kusan(0)
        self.sira = []
        self.mola, self.cikis = 4, 0
        self.sahayi_temizle()
        self.bomba = 3
        aksiyon_sifirla()
        self.seri = self.kafa_seri = self.bicak_seri = 0
        self.seri_kalan = self.duyuru_kalan = 0
        self.vurus_tipi = 'mermi'
        self.bicak_t = 0
        bicak.enabled = False
        self.bitti = False
        yaz(orta_yazi, '')

    def kusan(self, i):
        self.secili = i
        self.no += 1                      # bekleyen doldurmayı iptal et
        self.dolduruyor = False
        self.bekleme = .25
        for n, g in enumerate(gorunumler):
            g.enabled = n == i

    def sec(self, i):
        ad, fiyat = SILAHLAR[i][:2]
        if i not in self.sahip:
            if self.para < fiyat:
                yazi_ucur(f'{ad}: {fiyat}$ gerekli', color.orange)
                return
            self.para -= fiyat
            self.sahip.add(i)
            yazi_ucur(f'{ad} alındı!', color.yellow)
        self.kusan(i)

    def can_al(self):
        if self.can < 100 and self.para >= 200:
            self.para -= 200
            self.can = min(100, self.can + 50)
            yazi_ucur('+50 CAN', color.lime)

    def hasar_al(self, miktar):
        if self.bitti:
            return
        self.can -= miktar
        anim.sarsinti_baslat(.25, min(.06 + miktar * .004, .18))
        kirmizi.alpha = .45
        if self.can <= 0:
            self.can = 0
            self.bitir()

    def update(self):
        self.fps_sure += time.dt
        self.fps_kare += 1
        if self.fps_sure >= .5:
            yaz(fps_yazi, f'FPS: {round(self.fps_kare / self.fps_sure)}')
            self.fps_sure = self.fps_kare = 0
        animasyon_guncelle()
        aksiyon_guncelle()
        if self.sinematik_kalan > 0:
            self.sinematik_kalan -= time.dt
            if self.sinematik_kalan <= 0 or self.bitti:
                sinematik_bitir()
        duyuru.enabled = not self.bitti and self.duyuru_kalan > 0
        if not self.bitti:
            self.duyuru_kalan = max(0, self.duyuru_kalan - time.dt)
            self.seri_kalan = max(0, self.seri_kalan - time.dt)
        kombo_yazi.enabled = not self.bitti and self.seri_kalan > 0 and self.seri >= 2
        if kombo_yazi.enabled:
            yaz(kombo_yazi, f'KOMBO x{self.seri}  ' + '|' * int(self.seri_kalan * 4 + 1))
        if kirmizi.alpha > 0:
            kirmizi.alpha = max(0, kirmizi.alpha - time.dt)
        # harita sınırı: ne olursa olsun içeride kal
        player.x = clamp(player.x, -15.8, 15.8)
        player.z = clamp(player.z, -9.8, 38.5)
        player.y = 0
        egik = held_keys['c'] and not self.bitti
        player.camera_pivot.y = lerp(player.camera_pivot.y, .9 if egik else 2, min(time.dt * 14, 1))
        player.speed = 3.5 if egik else 7
        if self.ses_kalan > 0:
            self.ses_kalan -= time.dt
            if self.ses_kalan <= 0:
                silah_sesi.stop(destroy=False)
        if self.bitti:
            return
        self.bekleme = max(0, self.bekleme - time.dt)
        w = SILAHLAR[self.secili]

        nisan = held_keys['right mouse']
        camera.fov = lerp(camera.fov, w[9] if nisan else 90, time.dt * 12)
        hedef_pos = Vec3(0, -.27, .8) if nisan else Vec3(.45, -.4, .9)
        silah.position = lerp(silah.position, hedef_pos, time.dt * 12)
        silah.rotation_x = lerp(silah.rotation_x, 40 if self.dolduruyor else 0, time.dt * 12)
        silah.enabled = not (nisan and self.secili == 3) and self.bicak_t <= 0     # dürbün / bıçak
        if self.bicak_t > 0:
            self.bicak_guncelle()

        if w[8] and held_keys['left mouse']:
            self.ates()

        # dalga yönetimi
        if self.mola > 0:
            self.mola -= time.dt
            yaz(dalga_yazi, f'DALGA {self.dalga + 1} GELİYOR: {int(self.mola) + 1}')
            if self.mola <= 0:
                self.dalga += 1
                for v in variller:
                    v.yenile()
                anim.dalga_gecisi_tetikle(self.dalga)
                banner.text = f'DALGA {self.dalga}'
                self.sira = dalga_listesi(self.dalga)
                if self.mod == 'siper':
                    self.sira = ['silahli'] * (2 + self.dalga) + (['patron'] if self.dalga % 5 == 0 else [])
                self.cikis = 0
        else:
            yaz(dalga_yazi, f'DALGA {self.dalga}   Zombi: {len(self.sira) + len(self.zombiler)}')
            self.cikis -= time.dt
            if self.sira and self.cikis <= 0 and len(self.zombiler) < (6 if self.mod == 'siper' else 10):
                self.zombiler.append(Zombi(self.sira.pop(), self.dalga))
                if self.zombiler[-1].tur == 'patron':
                    patron_girisi()
                self.cikis = max(.4, 1.8 - self.dalga * .1)
            if not self.sira and not self.zombiler:
                self.para += 100 * self.dalga
                yazi_ucur(f'DALGA TEMİZ! +{100 * self.dalga}$', color.yellow)
                self.mola = 10
                self.bomba += 1

        yaz(durum_yazi, f'CAN: {self.can}\nPARA: {self.para}$\nLEŞ: {self.oldurulen}\nBOMBA [G]: {self.bomba}\nREKOR DALGA: {self.rekor}')
        durum = 'DOLDURULUYOR' if self.dolduruyor else f'{self.mermiler[self.secili]}/{w[3]}'
        yaz(mermi_yazi, f'{w[0]}: {durum}')
        satirlar = ['DÜKKAN']
        for i, s in enumerate(SILAHLAR):
            etiket = 'SEÇİLİ' if i == self.secili else 'sende' if i in self.sahip else f'{s[1]}$'
            satirlar.append(f'[{i + 1}] {s[0]} - {etiket}')
        satirlar.append('[H] +50 can - 200$')
        yaz(dukkan_yazi, '\n'.join(satirlar))

    def doldur(self):
        w = SILAHLAR[self.secili]
        if self.bitti or self.dolduruyor or self.mermiler[self.secili] == w[3]:
            return
        self.dolduruyor = True
        invoke(self.doldu, self.no, delay=w[5])

    def doldu(self, no):
        if no == self.no:
            self.mermiler[self.secili] = SILAHLAR[self.secili][3]
            self.dolduruyor = False

    def les_kombosu(self):
        self.seri = self.seri + 1 if self.seri_kalan > 0 else 1
        self.seri_kalan = KOMBO_SURE
        self.kafa_seri = self.kafa_seri + 1 if self.vurus_tipi == 'kafa' else 0
        self.bicak_seri = self.bicak_seri + 1 if self.vurus_tipi == 'bicak' else 0
        odul, adlar = 0, []
        if self.seri >= 2:
            ad, para = {2: ('ÇİFT LEŞ', 50), 3: ('ÜÇLÜ LEŞ', 100)}.get(self.seri, ('KATLİAM', 200))
            adlar.append(ad)
            odul += para
        if self.kafa_seri and self.kafa_seri % 3 == 0:
            adlar.append('KESKİN GÖZ')
            odul += 150
        if self.bicak_seri and self.bicak_seri % 3 == 0:
            adlar.append('KASAP (+20 can)')
            odul += 200
            self.can = min(100, self.can + 20)
        if odul:
            self.para += odul
            duyuru.text = f'{" + ".join(adlar)}  +{odul}$'   # eskisinin yerine yazılır
            self.duyuru_kalan = 1.2

    def bicakla(self):
        if self.bicak_t > 0:
            return
        self.no += 1                      # doldurma yarıda kesilir
        self.dolduruyor = False
        self.bicak_t = BICAK_SURE
        self.bicak_vurdu = False
        bicak.enabled = True
        silah.enabled = False
        if ursfx:
            ursfx([(0, 0), (.03, .6), (.07, .4), (.11, .2), (.16, 0)], volume=.4, wave='noise', pitch=8, speed=1.5)

    def bicak_guncelle(self):
        self.bicak_t -= time.dt
        gecen = 1 - max(self.bicak_t, 0) / BICAK_SURE
        k = clamp((gecen - .15) / .45, 0, 1)
        k = k * k * (3 - 2 * k)          # sağ üstten sol alta savurma
        bicak.position = lerp(Vec3(.55, .02, .85), Vec3(-.35, -.3, .75), k)
        bicak.rotation = lerp(Vec3(0, -20, 35), Vec3(15, 25, -100), k)
        if not self.bicak_vurdu and gecen >= .3:
            self.bicak_vurdu = True
            self.bicak_vur()
        if self.bicak_t <= 0:
            bicak.enabled = False

    def bicak_vur(self):
        bakis = Vec3(camera.forward.x, 0, camera.forward.z).normalized()
        adaylar = []
        for z in self.zombiler:
            fark = Vec3(z.x - player.x, 0, z.z - player.z)
            mesafe = fark.length()
            if mesafe <= 2.2 + z.boy * .6 and (mesafe < .5 or bakis.dot(fark / mesafe) > .55):
                adaylar.append((mesafe, z))
        if not adaylar:
            return
        z = min(adaylar, key=lambda a: a[0])[1]
        nokta = z.world_position + Vec3(0, 1.3 * z.boy, 0)
        for _ in range(10):
            Parca(nokta, renk('#c01515'))
        self.vurus_tipi = 'bicak'
        z.hasar(8, nokta)                 # tank ve patron birden fazla kesik ister
        if z.olu:
            self.para += 50
            yazi_ucur('KARAMBİT! +50$', color.red)

    def ates(self):
        if self.bicak_t > 0 or self.bitti or self.dolduruyor or self.bekleme > 0 or not mouse.locked:
            return
        ad, _, guc, _, ara, _, sacma, dagilma, _, _ = SILAHLAR[self.secili]
        if self.mermiler[self.secili] <= 0:
            ses('bos')
            self.doldur()
            return
        self.mermiler[self.secili] -= 1
        self.bekleme = ara
        if silah_sesi:
            silah_sesi.stop(destroy=False)
            silah_sesi.play()
            self.ses_kalan = SES_SURESI
        else:
            ses('ates')
        alev.enabled = True
        invoke(setattr, alev, 'enabled', False, delay=.05)
        aksiyon.geri_tepme_tetikle(GERI_TEPME[self.secili])
        silah.rotation_x = -12

        vurulanlar = {}
        for _ in range(sacma):
            yon = camera.forward + Vec3(*[random.uniform(-dagilma, dagilma) for _ in range(3)])
            v = raycast(camera.world_position, yon.normalized(), distance=100, ignore=(player,))
            if not v.hit:
                continue
            if isinstance(v.entity, Varil):
                v.entity.atesle()
                continue
            z = getattr(v.entity, 'zombi', None)
            if z is None:
                Parca(v.world_point, renk('#c9b79c'))
                continue
            kafadan = v.entity.bolge == 'kafa'
            toplam, _, _ = vurulanlar.get(z, (0, None, False))
            vurulanlar[z] = (toplam + guc * (3 if kafadan else 1), v.world_point, kafadan)
        for z, (miktar, nokta, kafadan) in vurulanlar.items():
            if kafadan:
                yazi_ucur('KAFADAN!', color.yellow)
                if self.mod == 'siper' and z.tur == 'silahli':
                    miktar = max(miktar, z.can)      # siper modunda tek atış
            self.vurus_tipi = 'kafa' if kafadan else 'mermi'
            z.hasar(miktar, nokta)

    def bitir(self):
        self.bitti = True
        silah.enabled = True
        yeni = self.dalga > self.rekor
        if yeni:
            self.rekor = self.dalga
            try:
                SKOR_DOSYASI.write_text(str(self.rekor))
            except OSError:
                pass
        yaz(durum_yazi, 'CAN: 0')
        yaz(orta_yazi, f'ÖLDÜN!\n\nDalga: {self.dalga}\nLeş: {self.oldurulen}\n'
                          f'{"YENİ REKOR!" if yeni else f"Rekor dalga: {self.rekor}"}\n\n'
                          'ENTER: tekrar   M: menü')

    def input(self, key):
        if key == 'm':
            self.menu()
        elif self.bitti:
            if key in ('1', '2') and orta_yazi.son.startswith('ZOMBİ'):
                self.basla('dalga' if key == '1' else 'siper')
            elif key == 'enter' and orta_yazi.son.startswith('ÖLDÜN'):
                self.basla()
            return
        if self.bitti or key in ('enter',) or (orta_yazi.son and key in ('1', '2')):
            return
        if key == 'left mouse down':
            self.ates()
        elif key == 'r':
            self.doldur()
        elif key == 'g':
            self.bomba_at()
        elif key == 'v':
            self.bicakla()
        elif key in ('1', '2', '3', '4'):
            self.sec(int(key) - 1)
        elif key == 'h':
            self.can_al()
        elif key == 'n' and self.mola > 0:
            self.mola = .01


class Duraklat(Entity):
    """Oyun dururken de ESC tuşunu dinler."""
    def __init__(self):
        super().__init__(ignore_paused=True)
        self.yazi = Text('DURAKLATILDI\nDevam: ESC   Çıkış: Q', origin=(0, 0), scale=2,
                         enabled=False, ignore_paused=True)

    def input(self, key):
        if key == 'escape':
            application.paused = not application.paused
            self.yazi.enabled = application.paused
            mouse.locked = not application.paused
        elif key == 'q' and application.paused:
            application.quit()


oyun = Oyun()
Duraklat()
oyun.menu()
app.run()
