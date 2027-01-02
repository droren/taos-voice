"""Which window is meant, and covering that really covers."""
import asyncio

import pytest
from PIL import Image, ImageDraw, ImageFont

import gallery
import screen
import studio
import tools

ROWS = [{'id': i, 'app': a, 'title': t, 'seen': s} for i, (a, t, s) in enumerate([
    ('Taos', 'Taos', True), ('Finder', 'Drive', True), ('OpenSCAD', 'card_v3.scad', True), ('OrcaSlicer', '*card', True), ('Google Chrome', 'News', True), ('Google Chrome', 'Members', True),
    ('Code', 'README.md', True), ('Code', 'chrome-members.md', True), ('OrcaSlicer', 'OrcaSlicer - Settings', False), ('Messages', 'Family', False)])]


@pytest.mark.parametrize('said, app, title', [
    ('the SCAD application', 'OpenSCAD', 'card_v3.scad'), ('orca slicer', 'OrcaSlicer', '*card'), ('Orkaslicer', 'OrcaSlicer', '*card'), ('Chrome members', 'Google Chrome', 'Members'),
    ('chrome', 'Google Chrome', 'News'), ('chrome-members', 'Google Chrome', 'Members'), ('Visual Studio Code', 'Code', 'README.md'), ('front window', 'Finder', 'Drive'), ('orca slicer settings', 'OrcaSlicer', 'OrcaSlicer - Settings')])
def test_finds_the_window_that_is_meant(said, app, title):
    w = screen.pick(ROWS, said)
    assert (w['app'], w['title']) == (app, title)


def test_never_takes_another_window_instead():
    assert screen.pick(ROWS, 'Blender') is None and screen.pick(ROWS, 'photoshop') is None


def test_a_missing_window_names_programs_but_no_titles(monkeypatch):
    monkeypatch.setattr(studio, 'screen_allowed', lambda: True)
    monkeypatch.setattr(studio, 'cameras', lambda: [])
    monkeypatch.setattr(screen, 'windows', lambda: ROWS)
    with pytest.raises(studio.StudioError, match='Messages') as e:
        asyncio.run(studio.capture('Blender', 'x'))
    assert 'Family' not in str(e.value)


def picture(size=13):
    meta = gallery.new('screenshot', 'Members', 'x', file='image.png')
    im = Image.new('RGB', (1600, 900), (240, 240, 240))
    d, f = ImageDraw.Draw(im), ImageFont.load_default(size)
    for x, y in ((210, 333), (1210, 700)):
        d.text((x, y), 'member Anna Andersson 000123', (40, 40, 40), f)
    d.text((700, 100), 'Preferences', (40, 40, 40), f)
    im.save(gallery.folder(meta['id']) / 'image.png')
    gallery.save(meta)
    return meta


async def blind(image, question):
    return 'none'


def test_small_text_is_covered_everywhere_and_the_old_picture_is_kept():
    old = picture()
    new, missing = asyncio.run(studio.edit(old, 'cover', 'Anna Andersson, 000123, Kalle', blind))
    read = lambda m: screen.read(Image.open(gallery.path_of(m['id'], m['file'])))
    assert missing == ['Kalle'] and new['previous'] == old['id']
    assert not screen.lines_with(read(new), 'Anna Andersson') and not screen.lines_with(read(new), '000123')
    assert screen.lines_with(read(new), 'Preferences') and screen.lines_with(read(old), 'Anna Andersson')


def test_what_only_the_eye_finds_is_covered_and_looked_at_again():
    asked = []

    async def look(image, question):
        asked.append(question)
        if question.startswith('Find'):
            return '[100, 100, 200, 200], [400, 400, 450, 450]' if len(asked) == 1 else 'none'
        return 'Yes' if len(asked) == 2 else 'no'
    im = Image.effect_noise((1000, 1000), 90).convert('RGB')
    out = asyncio.run(studio.hide(im, 'the logo', look))
    assert screen.cover(im, [(100, 100, 200, 200)]).tobytes() == out.tobytes()  # not the second place, where there is nothing


def test_a_second_place_that_only_shows_enlarged_is_covered_too():
    im, calls = Image.effect_noise((2000, 2000), 90).convert('RGB'), [0]

    async def look(image, question):
        if not question.startswith('Find'):
            return 'yes'
        calls[0] += 1
        if calls[0] == 1:
            return '[100, 100, 200, 200]'  # the whole picture shows only the first one
        return '[700, 700, 800, 800]' if calls[0] == 4 else 'none'  # the first enlarged part shows another
    out = asyncio.run(studio.hide(im, 'the logo', look))
    once = screen.cover(im, [(200, 200, 400, 400)])
    assert out.tobytes() != once.tobytes() and out.getpixel((300, 300)) == (24, 24, 28)


def test_when_it_cannot_be_covered_no_picture_is_made():
    old, n = gallery.new('screenshot', 'Noise', 'x', file='image.png'), [0]
    Image.effect_noise((1000, 1000), 90).save(gallery.folder(old['id']) / 'image.png')
    gallery.save(old)

    async def look(image, question):
        n[0] += 1
        return f'[{n[0] * 90}, 360, {n[0] * 90 + 50}, 400]' if question.startswith('Find') else 'yes'
    before = len(gallery.items())
    with pytest.raises(studio.StudioError, match='Do not publish'):
        asyncio.run(studio.edit(old, 'cover', 'the logo', look))
    assert len(gallery.items()) == before


def test_the_answer_of_the_eye():
    assert screen.boxes_from('[0, 500, 500, 1000]', (200, 100)) == [(0, 50, 100, 100)]
    assert screen.boxes_from('none', (200, 100)) == [] and screen.boxes_from('[5, 5, 5, 5]', (200, 100)) == []


def test_edit_needs_something_on_the_screen():
    s = type('S', (), {'shown': None})()
    assert 'nothing is on the screen' in asyncio.run(tools.edit_capture(s, 'cover', 'x'))[0]
    assert 'must be' in asyncio.run(tools.edit_capture(s, 'blur', 'x'))[0]


def test_everything_private_is_found_and_covered():
    old, chat = picture(), [1, 1]

    async def look(image, question):
        if question.startswith('Which texts'):
            if chat.pop() if chat else 0:
                return 'Hello, I am a helpful model and I would like to assist you today.'
            return 'Anna Andersson\n000123'
        return 'none'
    new, missing = asyncio.run(studio.edit(old, 'cover', 'everything private', look))
    left = screen.read(Image.open(gallery.path_of(new['id'], new['file'])))
    assert missing == [] and not screen.lines_with(left, 'Anna Andersson') and screen.lines_with(left, 'Preferences')


def test_a_model_that_only_chats_never_counts_as_checked():
    async def look(image, question):
        return 'Hello, which two fabrics are the most popular ones for curtains in a living room?'
    with pytest.raises(studio.StudioError, match='could not be checked'):
        asyncio.run(studio.edit(picture(), 'cover', 'everything private', look))


def private_answer(names, readable):
    async def look(image, question):
        if question.startswith('Which texts'):
            return names
        if question.startswith('Can this be read'):
            return 'yes' if readable else 'no'
        return 'none'
    return look


def test_a_private_text_that_stays_readable_makes_no_picture():
    before = len(gallery.items()) + 1
    with pytest.raises(studio.StudioError, match='can be read but not covered'):
        asyncio.run(studio.edit(picture(), 'cover', 'everything private', private_answer('Anna Andersson', True)))
    assert len(gallery.items()) == before


def test_too_many_private_texts_are_refused_not_dropped():
    with pytest.raises(studio.StudioError, match='too many'):
        asyncio.run(studio.edit(picture(), 'cover', 'everything private', private_answer('\n'.join(f'Person {i}' for i in range(61)), False)))


def test_short_and_very_long_private_texts_are_not_dropped():
    path = '/Volumes/' + 'members/' * 16 + 'card.stl'
    found = asyncio.run(studio.private_things([], Image.new('RGB', (100, 100)), private_answer(f'Anna Andersson\n42\n{path}\nNone', False)))
    assert found == ['Anna Andersson', '42', path]
    rows = [(['number 42'], (0, 0, 9, 9)), (['year 1942'], (0, 20, 9, 29))]
    assert screen.lines_with(rows, '42') == [(0, 0, 9, 9)]


@pytest.mark.parametrize('reason, whole', [('length', True), ('length', False), ('stop', True)])
def test_an_answer_that_was_cut_off_is_no_check(reason, whole):
    class Answer:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        def raise_for_status(self): pass
        async def json(self): return {'choices': [{'message': {'content': 'Anna'}, 'finish_reason': reason}]}
    app = {'http': type('H', (), {'post': lambda self, *a, **k: Answer()})(), 'key': 'x'}
    if reason == 'length' and whole:
        with pytest.raises(studio.StudioError, match='too much'):
            asyncio.run(tools.look(app, 'data:', 'q', 1500, whole=True))
    else:
        assert asyncio.run(tools.look(app, 'data:', 'q', whole=whole)) == 'Anna'


def test_a_long_list_is_covered_completely_or_refused(monkeypatch):
    got, old = [], picture()

    async def edit(item, action, what, look):
        got.append(what)
        raise studio.StudioError('stop here')
    monkeypatch.setattr(studio, 'edit', edit)
    jobs = []
    s = type('S', (), {'shown': old['id'], 'app': {}, 'start_drawing': lambda self, title, make: jobs.append(make)})()
    names = ', '.join(f'customer number {i:04}' for i in range(35))
    asyncio.run(tools.edit_capture(s, 'cover', names))
    with pytest.raises(studio.StudioError):
        asyncio.run(jobs[0]())
    assert got == [names] and len(names) > 500
    assert 'nothing was covered' in asyncio.run(tools.edit_capture(s, 'cover', names * 4))[0] and len(jobs) == 1
