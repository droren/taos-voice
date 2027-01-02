"""What is on the screen: finds the window that is meant, and crops or covers parts of a picture.

Text is found with Apple's own recognition, which gives exact places. A model that looks is only asked for things without text.
"""
import base64
import difflib
import io
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

JUNK = {'Window Server', 'Dock', 'Control Centre', 'Control Center', 'Notification Centre', 'Notification Center', 'loginwindow', 'Spotlight', 'Wallpaper'}
FILLER = {'the', 'app', 'application', 'window', 'program', 'of', 'my', 'open', 'page', 'on', 'in', 'with', 'from', 'tab', 'screen'}
PART, LAP = 900, 300  # pixels
SAME = str.maketrans('01i|', 'olll')


def windows():
    """Ordinary windows, the front one first. Those on another desktop come last."""
    import Quartz
    found = []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll | Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID) or []:
        b, app, title = w['kCGWindowBounds'], str(w.get('kCGWindowOwnerName') or ''), str(w.get('kCGWindowName') or '')
        seen = bool(w.get('kCGWindowIsOnscreen'))
        if w['kCGWindowLayer'] == 0 and w.get('kCGWindowAlpha', 1) > 0 and b['Width'] >= 200 and b['Height'] >= 120 and app not in JUNK and (seen or title):
            found.append({'id': int(w['kCGWindowNumber']), 'app': app, 'title': title, 'seen': seen})
    return sorted(found, key=lambda w: not w['seen'])


def displays():
    import Quartz
    return int(Quartz.CGGetActiveDisplayList(16, None, None)[2])


def flat(text):
    return re.sub(r'[^\w]+', '', text.lower())


def pick(rows, wanted, me='Taos'):
    """The window that is meant, or None. Names arrive by ear: "orca slicer" is OrcaSlicer, and "scad" is OpenSCAD."""
    words = [w for w in re.findall(r'\w+', wanted.lower().replace('visual studio', 'code')) if w not in FILLER]
    if not words or words == ['front']:
        return next((w for w in rows if w['seen'] and w['app'] != me), None)
    # A program that is named comes first; a title in another program never wins over it
    named = {w['app']: sum(len(x) > 2 and flat(x) in flat(w['app']) for x in words) for w in rows}
    if any(named.values()):
        rows = [w for w in rows if named[w['app']] == max(named.values())]
    whole, best = ''.join(words), None
    for i, w in enumerate(rows):
        app, title = flat(w['app']), flat(w['title'])
        score = 0
        if whole == app:
            score = 100
        elif len(whole) > 2 and (whole in app or app in whole and len(app) > 3):
            score = 80
        elif len(whole) > 2 and whole in title:
            score = 60
        else:
            near = difflib.SequenceMatcher(None, whole, app).ratio()
            score = 40 * near if near >= 0.7 else 0
        # "Chrome Logen": the title decides between several windows of one program
        extra = sum(len(x) > 2 and flat(x) in title and flat(x) not in app for x in words)
        score = max(score, 50 if named[w['app']] and extra else 0)
        if score:
            key = (score + 5 * extra, w['seen'], -i)
            if best is None or key > best[0]:
                best = (key, w)
    return best and best[1]


# ---- text in a picture
def recognise(file):
    import Vision
    from Foundation import NSURL
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setUsesLanguageCorrection_(False)
    request.setMinimumTextHeight_(0.0)
    ok, error = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(file)), None).performRequests_error_([request], None)
    if not ok:
        raise OSError(f'the text in the picture could not be read: {error}')
    for r in request.results() or []:
        b = r.boundingBox()
        yield [str(c.string()) for c in r.topCandidates_(3)], (b.origin.x, 1 - b.origin.y - b.size.height, b.origin.x + b.size.width, 1 - b.origin.y)


def read(im):
    """[(readings, (left, top, right, bottom))] in pixels: the whole, and enlarged parts that overlap, because small text is missed otherwise."""
    im, out = im.convert('RGB'), []
    spots = [(0, 0, im.width, im.height, 1)]
    spots += [(x, y, min(x + PART, im.width), min(y + PART, im.height), 2) for y in range(0, max(im.height - LAP, 1), PART - LAP) for x in range(0, max(im.width - LAP, 1), PART - LAP)]
    with tempfile.TemporaryDirectory() as d:
        for x0, y0, x1, y1, scale in spots:
            part, w, h = im.crop((x0, y0, x1, y1)), x1 - x0, y1 - y0
            part.resize((w * scale, h * scale), Image.LANCZOS).save(f'{d}/p.png', compress_level=1)
            for texts, (a, b, c, e) in recognise(Path(d) / 'p.png'):
                out.append((texts, (x0 + a * w, y0 + b * h, x0 + c * w, y0 + e * h)))
    return out


def parts(im, most=12):
    """[(piece, its box)]: overlapping and enlarged, for a model that looks. One-coloured pieces are left out."""
    side = max(700, int((im.width * im.height / most) ** 0.5 * 1.25))
    step, out = int(side * 0.8), []
    for y in range(0, max(im.height - side // 5, 1), step):
        for x in range(0, max(im.width - side // 5, 1), step):
            box = (x, y, min(x + side, im.width), min(y + side, im.height))
            p = im.crop(box)
            if any(high - low > 24 for low, high in p.getextrema()):
                out.append((p.resize((p.width * 2, p.height * 2), Image.LANCZOS) if side < 801 else p, box))
    return out


def plain(text):
    return flat(text).translate(SAME)


def lines_with(found, wanted):
    """Where a text stands. Also when it is cut by the edge of a part, or split into words."""
    want = plain(wanted)
    words = [plain(w) for w in wanted.split() if len(plain(w)) > 2]
    hits = []
    for texts, box in found:
        for t in map(plain, texts) if len(want) > 2 else ():
            if want in t or any(w in t for w in words):
                hits.append(box)
                break
        if 0 < len(want) < 3 and any(want == plain(w) for t in texts for w in t.split()):  # "42" is not a part of "1942"
            hits.append(box)
    return hits


# ---- changing a picture
def grow(box, size, by):
    return max(0, int(box[0] - by)), max(0, int(box[1] - by)), min(size[0], int(box[2] + by)), min(size[1], int(box[3] + by))


def cover(im, boxes):
    """Solid, never blurred: blurred text can be read again."""
    out = im.convert('RGB')
    draw = ImageDraw.Draw(out)
    for b in boxes:
        draw.rectangle(grow(b, im.size, max(4, (b[3] - b[1]) * 0.2)), fill=(24, 24, 28))
    return out


def boxes_from(text, size):
    """The answer of a model that looks: [left, top, right, bottom] from 0 to 1000, once per place."""
    out = []
    for m in re.finditer(r'\[\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)[,\s]+(\d+)\s*\]', text or ''):
        a, b, c, d = (min(int(v), 1000) for v in m.groups())
        if c - a >= 3 and d - b >= 3:
            out.append((a * size[0] / 1000, b * size[1] / 1000, c * size[0] / 1000, d * size[1] / 1000))
    return out


def data_url(im, widest=1600):
    small, b = im.convert('RGB'), io.BytesIO()
    small.thumbnail((widest, widest))
    small.save(b, 'JPEG', quality=90)
    return 'data:image/jpeg;base64,' + base64.b64encode(b.getvalue()).decode()
